# UI: where the viewers are, how they look, and what the user controls

This is the UI part of the browser (`WHAT.md`, "The four parts"). It decides
where the viewers are, how they look and what the user controls, and never
what is inside a viewer. It is the library module `ui`: plain Rust with no
window and no web view, so all of it is tested directly (`ui.tests.md`), and
`main.md` wires it to the views.

What the user does arrives in main as an event, and main asks this part
what it means:

1. **The navigator** is the list of rows and sections in the menu pane and
   the rules for changing it: which row is selected, which of its pages has
   the focus, each row's split, and how rows and sections are made,
   rearranged and closed. Main calls its operations and
   builds and places the views from what it then holds.
2. **The address field** goes both ways. Text the user typed is shaped
   into a URL to load (`normalize_input`), and the URL the engine reports is
   split for display, with its registrable domain emphasized (`display`).
3. **The layout** turns the window's size, whether the pane is open, and
   what the selected row holds into a rectangle for each view
   (`arrange`), and turns a drag of a divider into its new place
   (`edge_at`).
4. **The messages** from the browser's own views (the navigation bar, the
   rows pane, the launcher, the right pane of notices and downloads, the
   Settings window, the popup, the find bar and the error page) are
   parsed into a closed set before main acts on them (`parse`,
   `parse_pane`, `parse_launcher`, `parse_notices`, `parse_popup`,
   `parse_find`, `parse_settings`, `parse_error_page`). A terminal's
   messages are the viewer's (`viewer.md`), and a table's grid's the
   grid's (`grid.md`), read the same way.
5. **The state sent back** to the bar and the pane is what they display
   (`ChromeState`, `PaneState`). `Ui` holds the rows with the rest of what
   the user controls (the pane, the pane's notice, the downloads list) and computes the layout and that state from it.
   **The downloads list** (`DownloadList`) is this run's downloads, as the
   engine reports them, kept in memory only (D104).
6. **The user's navigation** is marked on each content view
   (`ViewNavigator`), so that main saves the navigator when a navigation the
   user started commits (D58).
7. **The file** is `navigator.toml`, which the navigator is saved in and
   read back from (`to_toml`, `from_toml`): the rows, the sections, the
   selection, the focus, the splits, the pages' zoom, the pane and the
   window's frame. `NavigatorFile` reads it at
   launch, sets it aside when damaged, and writes it when what it holds
   changes.
8. **The history** is `history.toml`, where visits are appended while
   the history's setting says to record them (`History`, D168).
9. **The settings** are `settings.toml`, what the user set in the
   Settings window (`Settings`, `SettingsFile`, D180, D198), the trust
   switch's members among them (`TrustLinks`), the appearance
   (`Appearance`), the terminal's shell and font, and the window's size and
   keys (`settings_size`, `closes_settings`).
10. **The favorites** are `favorites.toml`, the pages the user starred
   with the bar's star and the lanes starred whole, in named sections or
   loose, which the pane's Favorites tab lists, and the launcher every
   favorite in that order (`Favorites`, `FavoritesFile`, M6 T16, T36).
   Opening a lane favorite from the launcher opens it in the launcher's
   place; opening one from the Favorites tab still opens a new lane;
   **the pane's History and Favorites tabs** are what those two tabs show
   and how their lists are filtered, paged and sent (`history_pane`,
   `favorites_pane`, M6 T36).
   **The saved queries** are `queries.toml`, every table filter that ran,
   one list for every table in order of use, which each table's filter
   field suggests (`Queries`, `QueriesFile`, W7 task 6).
11. **The keys** (D166, D180) are which command each key is on each
   system, which a page may never take, the second keys of Next and
   Previous lane (Linux's way out of a terminal), where a key goes by what holds the keyboard, the menus that carry them on each system (the Mac's
   menu bar, its app menu's `APP_MENU` included, Linux's ☰ menu), how each system writes a key, the Keyboard
   Shortcuts window's lists, and the view that shows the ☰ menu and the
   panels it opens (`Command`, `second_key`, `routed`, `menus`, `key_label`,
   `shortcuts`, `Popup`).
12. **Find, zoom and printing** (D139) are the zoom's steps and each
    page's level, and the find bar's state, place and messages
    (`ZOOM_LEVELS`, `FindBar`, `FindAnswer`, `find_bar`, `FindMessage`).
13. **The clock** is the one place the browser reads the time: the
    wall-clock stamps for file names, visits and the test log (`Clock`).

Trust is one switch for the whole open web (D154), which main holds and
flips; the UI shows it, in the bar's shield (`ChromeState`), and holds
what it switches: each behaviour it governs, with the user's setting
that links it to the switch or fixes it (`TrustLinks`, under "The
settings").

The sections below follow that order.

## The navigator

The navigator is the list in the menu pane: rows, in the user's order, each
holding one, two or three pages, a page being a web page, a terminal or the
launcher (D37, D177), and sections, named groups of rows that can be
collapsed (M6, as the Human ruled it on 2026-11-24). This section is that
list as data, together with the rules for which row is selected, which of
its pages has the focus, and how the user rearranges it. It holds no views.

The rules it implements:

- **The list.** The list holds items, in order: a row of its own (a loose
  row) or a section. A section has a name and its rows, in order, none or
  more, and is open or collapsed. A collapsed section's rows are out of
  sight in the pane, but for the selected row, which the pane draws
  under its header while it is selected and tucks back in once another
  row is (the Human's ruling of 2026-11-24, as Arc does). Rows don't
  have to be in a section, and a section holds rows only, never another
  section.
- **Rows.** A row holds one to three pages (`MAX_PAGES`), never none and
  never more. Its pages are in order, and first in the row is leftmost on
  screen (D37, D177). A row keeps the places of its dividers, the split of
  its pages (`dividers`), until its pages change or the browser quits: the
  split is kept in memory, shown again when the row is, and never saved,
  so every row starts evenly split after a restart (D39 as the Human ruled
  it on 2026-11-24).
- **Selection.** At most one row is selected and shown. A new navigator has
  none selected: the empty view (D54), where main shows the launcher. So
  does one read from the file: every launch starts at the launcher with
  nothing loaded, and every row as it was but none selected (D54 as the
  Human ruled it on 2026-11-24). The selection is never saved, so nothing
  records which row the user was in.
- **Focus.** The focus is a place in the selected row, the page clicked
  last; a click past the row's last page focuses the last, so a single
  page is the whole row and its focus is the first place. Selecting
  another row puts the focus on its first page; a page moved within the
  selected row, or into it, takes the focus (D179). A page leaving the
  selected row, by a move or a close, leaves the focus on its page if
  that is still there, and otherwise on the page now at its place, or on
  the last. The focus is the selected row's only, so it isn't saved
  either.
- **New.** New makes a launcher in a new loose row at the start of the
  Open tab, before any section, selects it, and focuses it (D118, D217). The launcher is a page of the
  launcher's kind, with no address; from it the user makes the row a terminal, or types an address in
  the bar, which makes it that web page. Either keeps the page's id.
- **A typed URL.** With a row selected, a typed URL navigates the focused
  page, even a terminal, which then becomes a web page (D42). With none
  selected, it makes a new page row as New does, selected and focused.
- **Rearranging.** A row can be moved to another place in the list, into a
  section or out of one. A page can be moved to another place in its own
  row (D178), into any other row with room, at a place in it, or out of
  its row into a new row of its own, leaving its old row either way
  (D179); rows in sections take part like any other. A section can be
  moved, renamed, collapsed or opened, and deleted.
- **Deleting a section** keeps its rows: they become loose rows where the
  section was, in its order, as Arc and Safari keep the tabs of a folder
  or tab group that is removed. Nothing is closed.
- **Closing.** Closing removes a page. A row left empty disappears (D41).
  If it was the selected row, a neighbouring row is selected, as tabs do:
  the next row, or the previous if it was the last, among the rows Next
  row walks from it, the rows the pane draws: a row closed under a
  collapsed section's header selects the next row drawn, never a hidden
  row of its section. With no row the pane draws left the empty view
  shows (D54), even if rows are left in collapsed sections. A new page
  from a page that closes
  itself selects its opener's row instead, if the opener is still there
  (M5's Q27, as the Human ruled it).
- **Next and previous row** walk the rows the pane draws, in the list's
  order: those in open sections included, a collapsed section's rows
  passed over but for the selected one drawn under its header, so from
  that row they leave the section at once, and its hidden rows stay
  hidden (keyboard order follows what is in sight, as in Finder's or
  Arc's lists). Choosing a neighbour on a close walks the same way.
- **Ids.** Every page, row and section has an id unique among them. A new
  id never repeats one already present.
- **Titles, URLs and names** come from web pages or from the user, so they
  are bounded before they are kept.

An operation given an id it doesn't know changes nothing and reports false.

### Pages, rows and sections

Pages, rows and sections are saved in the file as they are, so they derive
serde's traits.

```rust
use serde::{Deserialize, Serialize};
```

A page is a web page, a terminal or a launcher. In the file, the kind is
written in lower case. Settings are not a page: they are a window of
their own, as Safari's (D198 as the Human amended it, 2026-11-25;
`main.md`, "The settings"). A file that holds a page of the
kind `settings`, the settings page that was once shown in a row (D188),
which no build wrote but a hand-written file may hold, is read without it
(`without_settings`, under "The file").

The launcher New opens (D118) is a kind of its own, as a terminal is, and
nothing else is the launcher: a launcher is a page with no address, but a
page with no address is not a launcher (UB-P1, as the Human ruled it on
2026-11-19). A page another page opens with no address (`window.open()`,
which WebKitGTK hands over with an empty URL) is a web page from the
start. Main shows our own view for a launcher, not a web page (`main.md`,
"The launcher"); choosing in it makes the page a web page or a terminal,
keeping its id. Files from before version 3 held a launcher as a web page
with no address, and are read with their launchers as launchers
(`old_launchers`, under "The file").

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    Page,
    Terminal,
    Launcher,
}
```

A row holds at most three pages (D177): three fit a page, its docs and a
terminal side by side, and more would make every page narrower than most
sites' phone layout on a laptop. A place in a row, which the focus and the
moves of a page name, is counted from 0, the leftmost.

```rust
pub const MAX_PAGES: usize = 3;
```

A page has an id, a title, a URL, its kind, and its zoom level where the
user zoomed it away from the default (`zoom`, under "Zoom"), which only a
web page holds. Every field but the zoom is required in the file, and a
key the format doesn't define makes the file damaged
(`deny_unknown_fields`). A page at the default has no zoom, and the file
leaves it out, so a page saved by a build before zoom was saved reads at
the default. A page whose kind changes in its place (Home, a new document
made over a launcher) is made anew, with no zoom; one whose address the user
types keeps it, as the page it is. Whether a page was made from a link
is not the page's: main holds it (`judged`, in `main.md`), and the file
writes and reads it beside the page (`Marks`, under "The file").

```rust
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Page {
    pub id: String,
    pub title: String,
    pub url: String,
    pub kind: Kind,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub zoom: Option<f64>,
}
```

`LinkFrom` is which kind of page's link a page was made from, which is
which refusal a Markdown file's page gets if its file now leads
elsewhere (`refused`, for `LinkWhy::Moved`; `Refused`, under "The error
page"): `markdown`, a Markdown page's (`Refused::MarkdownLink`), or
`page`, a web page's (`Refused::PageMarkdownLink`), or `file`, a local
web page's link opened behind to a file that is neither Markdown nor a
table, which macOS lets through only from the page's folder or below
(`Refused::PageFileLink`; `wrapper/mod.md`, `judge`), and whose lane is
checked again as it loads (main's `open_page`). A table file's page gets
the table link's refusal from any (main's `moved_refusal`). `file` is new
in version 6's files as W6's builds write them, and version 7 keeps it
(W5's `mode` is version 7's change). This build reads a
value it doesn't know as a mark checked as the page opens, whatever its
address (`lenient_link`, `unknown_link`); a build before `file` reads it
as `markdown`, which it checks only on a Markdown or table address, so
such a build opens an HTML lane marked `file` unchecked.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum LinkFrom {
    Markdown,
    Page,
    File,
}

impl LinkFrom {
    pub fn refused(self) -> Refused {
        match self {
            LinkFrom::Markdown => Refused::MarkdownLink(LinkWhy::Moved),
            LinkFrom::Page => Refused::PageMarkdownLink(LinkWhy::Moved),
            LinkFrom::File => Refused::PageFileLink(LinkWhy::Moved),
        }
    }
}
```

A Markdown page (W4) shows its file one of four ways, its `Mode` (W5,
the Human's rulings E3, E6, E7, 2026-12-05):

- `preview`, the viewer's page under the Markdown bar: what a Markdown
  page has always been, and what one with no mode is;
- `edit`, the editor: the bar, and the file's text in a text area;
- `split-edit` and `split-preview`, a split's two halves: two pages side
  by side in one lane, the editor (its bar's Edit and Preview greyed) on
  the left and the preview, with no bar, right beside it on its right.

Like a page's link mark, the mode is not the page's: main holds it, by
page id with the address it was set at (`Modes`), and the file writes it
beside the page (E5: a split's layout is kept over a restart, each half
with its mode). A page that has gone to another address has no mode
there, so it is a preview again.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum Mode {
    #[default]
    Preview,
    Edit,
    SplitEdit,
    SplitPreview,
}

pub type Modes = std::collections::HashMap<String, (String, Mode)>;

pub fn mode_of(modes: &Modes, page: &Page) -> Mode {
    modes.get(&page.id).filter(|(at, _)| *at == page.url).map_or(Mode::Preview, |&(_, mode)| mode)
}
```

A split is a `split-edit` page with its `split-preview` page right after
it in the same lane, at the same address. Anything that breaks the pair
leaves each half as itself, alone (the Human, 2026-12-05: closing the
preview leaves the editor page, in Edit; closing the editor leaves the
preview page, in Preview): `unsplit` turns a `split-edit` page with no
preview beside it into `edit`, and a `split-preview` page with no editor
beside it into `preview`, and forgets the modes of pages that are gone or
at another address. Closing a half is one way to break a pair; moving one
half to another lane, or a page between them, breaks it the same way, by
the same rule (the Agent's reading of the ruling: the rule names closing,
and a split's halves are only a split side by side). Main then brings
every Markdown page's views to its mode (`main.md`, `sync_all_markdown`).

```rust
impl Navigator {
    pub fn unsplit(&self, modes: &mut Modes) {
        let mut kept = Modes::new();
        for row in self.all() {
            for (at, page) in row.pages.iter().enumerate() {
                let mode = mode_of(modes, page);
                let beside = |at: Option<usize>, want: Mode| {
                    at.and_then(|at| row.pages.get(at)).is_some_and(|p| p.url == page.url && mode_of(modes, p) == want)
                };
                let now = match mode {
                    Mode::SplitEdit if !beside(Some(at + 1), Mode::SplitPreview) => Mode::Edit,
                    Mode::SplitPreview if !beside(at.checked_sub(1), Mode::SplitEdit) => Mode::Preview,
                    other => other,
                };
                if now != Mode::Preview {
                    kept.insert(page.id.clone(), (page.url.clone(), now));
                }
            }
        }
        *modes = kept;
    }
}
```

`split_beside` makes a split's preview: a new page right after `id` in
its lane, at its address and with its title, if the lane has room (D177:
at most `MAX_PAGES`), and gives its id. Its row stays selected, with the
editor focused. The modes are main's to set.

```rust
impl Navigator {
    pub fn split_beside(&mut self, id: &str) -> Option<String> {
        let s = self.spot_of(id)?;
        let at = self.row(s).place_of(id)?;
        if self.row(s).pages.len() >= MAX_PAGES {
            return None;
        }
        let editor = self.row(s).pages[at].clone();
        let page = Page { id: self.new_id(), title: editor.title, url: editor.url, kind: Kind::Page, zoom: None };
        let new = page.id.clone();
        self.row_mut(s).insert_page(at + 1, page);
        let row = self.row(s).id.clone();
        if self.selected.as_ref().is_some_and(|(r, _)| *r == row) {
            self.selected = Some((row, at));
        }
        Some(new)
    }

    pub fn lane_has_room(&self, id: &str) -> bool {
        self.spot_of(id).is_some_and(|s| self.row(s).pages.len() < MAX_PAGES)
    }
}
```

`is_launcher` says whether a page is the launcher, by its kind alone.

```rust
impl Page {
    pub fn is_launcher(&self) -> bool {
        self.kind == Kind::Launcher
    }
}
```

A row has an id, its dividers and its pages, in order, the first leftmost.
The pages are a list, so the type doesn't keep a row from being empty or
holding more than three: the operations below keep it, by never adding a
page to a full row and by removing a row its last page leaves, and a file
whose row holds none or more than three is refused (`check_rows`, under
"The file"). In the file the list is written as one `page` table per
page, in order.

`dividers` is the row's split, as `Content::Split` lays it out: each
divider's place, left to right, as its share of the width the pages
share, one fewer than the pages. Empty is the even split (D39, D177). It
lives only in memory, never in the file (D39 as the Human ruled it on
2026-11-24: kept until a restart, not over it). A drag of a divider sets it (`set_split`), and any
change to the row's pages (one joining, leaving, or moving within it)
evens it again, since a split is the shares of the pages it was dragged
for; a page changing its kind or address in its place keeps it. `split`
is the split to lay out: the dividers, or the even split while there are
none.

```rust
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Row {
    pub id: String,
    #[serde(skip)]
    pub dividers: Vec<f64>,
    #[serde(rename = "page")]
    pub pages: Vec<Page>,
}
```

`lone` is a new row of one page, evenly split. `ids` gives every id a row
holds, its own first, which the id count in `from_items` and the file's id
checks go through, so neither can forget a page; `place_of` is a page's
place in the row, if it is there. `insert_page` and `remove_page` are the
two changes to a row's pages, and both even its split.

```rust
impl Row {
    fn lone(id: String, page: Page) -> Row {
        Row { id, dividers: Vec::new(), pages: vec![page] }
    }

    fn ids(&self) -> impl Iterator<Item = &String> {
        std::iter::once(&self.id).chain(self.pages.iter().map(|p| &p.id))
    }

    fn place_of(&self, page: &str) -> Option<usize> {
        self.pages.iter().position(|p| p.id == page)
    }

    pub fn split(&self) -> Vec<f64> {
        if self.dividers.len() + 1 == self.pages.len() { self.dividers.clone() } else { equal_edges(self.pages.len()) }
    }

    fn insert_page(&mut self, at: usize, page: Page) -> usize {
        let at = at.min(self.pages.len());
        self.pages.insert(at, page);
        self.dividers.clear();
        at
    }

    fn remove_page(&mut self, at: usize) -> Page {
        self.dividers.clear();
        self.pages.remove(at)
    }
}
```

A section has an id, a name, whether it is collapsed, and its rows, in
order, none or more. Its name is free text, bounded as a title is
(`bounded_name`); two sections may have the same name, since their ids
tell them apart. In the file its rows are written as one `row` table each,
in order, a row's shape as a loose row's.

```rust
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Section {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub collapsed: bool,
    #[serde(default, rename = "row")]
    pub rows: Vec<Row>,
}
```

An item of the list is a loose row or a section; in the file each is an
`item` table whose `kind` says which. `rows` is the rows it holds: a loose
row is itself, a section its rows. `ids` gives every id it holds, a
section's own first.

```rust
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "lowercase")]
pub enum Item {
    Row(Row),
    Section(Section),
}

impl Item {
    pub fn id(&self) -> &str {
        match self {
            Item::Row(r) => &r.id,
            Item::Section(s) => &s.id,
        }
    }

    pub fn rows(&self) -> &[Row] {
        match self {
            Item::Row(r) => std::slice::from_ref(r),
            Item::Section(s) => &s.rows,
        }
    }

    fn rows_mut(&mut self) -> &mut [Row] {
        match self {
            Item::Row(r) => std::slice::from_mut(r),
            Item::Section(s) => &mut s.rows,
        }
    }

    fn ids(&self) -> impl Iterator<Item = &String> {
        let own = match self {
            Item::Section(s) => Some(&s.id),
            Item::Row(_) => None,
        };
        own.into_iter().chain(self.rows().iter().flat_map(Row::ids))
    }
}
```

### The navigator itself

The navigator holds the items, the selected row's id with the place that
has the focus, what the file keeps of the window (`pane` and `frame`,
below) and of the trust switch (`trusted`, D227), and where new ids come from (`Ids`). The items are kept in the one order the
pane shows them (PN19), a section's rows right after it, so the pane draws
the list in that order and works out where a drag drops from it, and the
two can't disagree. The selection and the focus are one `Option`, so with
nothing selected there is no focus to go stale.

`pane` is whether the menu pane is open, `tab` which of its tabs it
shows (`Tab`, below), and `frame` the window's place
and size (`Frame`, under "The window's frame"), if one is known: none
is the list's, but the file keeps them with it so that a relaunch opens
the window as it was (the Human's ruling of 2026-11-24: nothing changes
over a restart), and keeping them
here keeps one file and one save. `Ui` opens and closes the pane through
`set_pane` and changes its tab through `set_tab`, which says whether it
changed; main sets the frame as it saves (`set_frame`) and reads it as
it opens the window. `trusted` is the trust switch as last saved, off
in a new navigator and in a file that doesn't say (`set_trusted`). A new navigator has the pane closed, on its Open
tab, no frame, and the switch off.

The pane has three tabs (M6 T36, the Human's ruling of 2026-11-25):
**Open**, the list of lanes and sections this section is about;
**History**, the visits recorded (under "The history"); and
**Favorites**, the pages and lanes starred (under "The favorites"). They
look and work alike; only how an item gets there differs: by opening
it, by visiting it while the history records, or by the star. In the
file the tab is written in lower case.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Tab {
    #[default]
    Open,
    History,
    Favorites,
}

impl Tab {
    pub fn is_open(&self) -> bool {
        *self == Tab::Open
    }
}
```

`openers` names, for each new page from a page (`open_after`), the page
that opened it, so that its row can be selected when it closes itself
(`close_itself`); it is runtime state only, never saved, and so is
`reopenable`, the pages the user closed that Reopen closed row can bring
back (under "The keys' operations"). The fields are private, so every
change goes through the operations below and their rules.

```rust
#[derive(Debug)]
pub struct Navigator {
    items: Vec<Item>,
    selected: Option<(String, usize)>,
    pane: bool,
    tab: Tab,
    frame: Option<Frame>,
    trusted: bool,
    openers: std::collections::HashMap<String, String>,
    reopenable: Vec<ClosedPage>,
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

A navigator is made empty, from loose rows, or from items (as the file is
read), with nothing selected either way. `next` starts above the highest
number among the ids of the form `valid_id` accepts, sections' included,
so no new id repeats a present one; ids of other forms can't collide with
it.

```rust
impl Navigator {
    // Not `Default`: nothing uses one, and a derived one would start ids at 0.
    #[allow(clippy::new_without_default)]
    pub fn new() -> Self {
        Navigator::from_items(Vec::new())
    }

    pub fn from_rows(rows: Vec<Row>) -> Self {
        Navigator::from_items(rows.into_iter().map(Item::Row).collect())
    }

    pub fn from_items(items: Vec<Item>) -> Self {
        let next = items
            .iter()
            .flat_map(Item::ids)
            .filter(|id| valid_id(id))
            .filter_map(|id| id[1..].parse::<u64>().ok())
            .max()
            .map_or(1, |n| n + 1);
        Navigator {
            items,
            selected: None,
            pane: false,
            tab: Tab::Open,
            frame: None,
            trusted: false,
            openers: std::collections::HashMap::new(),
            reopenable: Vec::new(),
            next: Ids(std::rc::Rc::new(std::cell::Cell::new(next))),
        }
    }

    pub fn trusted(&self) -> bool {
        self.trusted
    }

    pub fn set_trusted(&mut self, trusted: bool) {
        self.trusted = trusted;
    }

    pub fn pane(&self) -> bool {
        self.pane
    }

    pub fn set_pane(&mut self, open: bool) {
        self.pane = open;
    }

    pub fn tab(&self) -> Tab {
        self.tab
    }

    pub fn set_tab(&mut self, tab: Tab) -> bool {
        let changed = self.tab != tab;
        self.tab = tab;
        changed
    }

    pub fn frame(&self) -> Option<Frame> {
        self.frame
    }

    pub fn set_frame(&mut self, frame: Frame) {
        self.frame = Some(frame);
    }
}
```

What is shown: the items, every row in the list's order (`rows`, a
section's rows where the section is), the selected row, the focused page,
a page by id, and `shown`, the ids of the pages on screen: the selected
row's, in order, none to three. Arranging, routing a click to a page and
dragging a divider all go by `shown`, so they agree on what the user sees.
`split` is the selected row's split, for the layout and a divider's drag,
and `set_split` sets it (`Ui::drag_divider`), saying whether it changed;
a split of the wrong length for the row's pages is refused.

```rust
impl Navigator {
    pub fn items(&self) -> &[Item] {
        &self.items
    }

    pub fn rows(&self) -> Vec<&Row> {
        self.all().collect()
    }

    pub fn selected(&self) -> Option<&str> {
        self.selected.as_ref().map(|(row, _)| row.as_str())
    }

    pub fn focused_page(&self) -> Option<&Page> {
        let (s, at) = self.focus_at()?;
        Some(&self.row(s).pages[at])
    }

    pub fn page(&self, id: &str) -> Option<&Page> {
        self.all().flat_map(|r| &r.pages).find(|p| p.id == id)
    }

    pub fn shown(&self) -> Vec<String> {
        self.focus_at().map_or(Vec::new(), |(s, _)| self.row(s).pages.iter().map(|p| p.id.clone()).collect())
    }

    pub fn split(&self) -> Vec<f64> {
        self.focus_at().map_or(Vec::new(), |(s, _)| self.row(s).split())
    }

    pub fn set_split(&mut self, edges: Vec<f64>) -> bool {
        let Some((s, _)) = self.focus_at() else { return false };
        let r = self.row_mut(s);
        if edges.len() + 1 != r.pages.len() || r.split() == edges {
            return false;
        }
        r.dividers = edges;
        true
    }
}
```

### Where a row is

A row is found by its `Spot`: the place of its section in the list, if it
is in one, and its place there, among the section's rows or among the
list's items. A spot is good until the list changes; the operations find
a row again by its id after a change.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct Spot {
    section: Option<usize>,
    at: usize,
}
```

`all` walks every row in the list's order; `spot` finds a row by its id
and `spot_of` the row holding a page; `row` and `row_mut` are the row at
a spot; `row_in` the row at a place of a section or of the list, if a row
is there. `remove_row` takes a row out at its spot, and `insert_row` puts
one at a place, clamped to the last place there, and gives the spot it
landed at. `section_index` is a section's place in the list, by its id,
and `section_id` the id of a spot's section, kept across changes that
move the section's place.

```rust
impl Navigator {
    fn all(&self) -> impl Iterator<Item = &Row> {
        self.items.iter().flat_map(Item::rows)
    }

    fn all_mut(&mut self) -> impl Iterator<Item = &mut Row> {
        self.items.iter_mut().flat_map(Item::rows_mut)
    }

    fn spot(&self, row: &str) -> Option<Spot> {
        self.spot_where(|r| r.id == row)
    }

    fn spot_of(&self, page: &str) -> Option<Spot> {
        self.spot_where(|r| r.place_of(page).is_some())
    }

    fn spot_where(&self, found: impl Fn(&Row) -> bool) -> Option<Spot> {
        self.items.iter().enumerate().find_map(|(k, item)| match item {
            Item::Row(r) => found(r).then_some(Spot { section: None, at: k }),
            Item::Section(s) => s.rows.iter().position(&found).map(|at| Spot { section: Some(k), at }),
        })
    }

    fn row(&self, s: Spot) -> &Row {
        match s.section {
            Some(k) => &self.items[k].rows()[s.at],
            None => &self.items[s.at].rows()[0],
        }
    }

    fn row_mut(&mut self, s: Spot) -> &mut Row {
        match s.section {
            Some(k) => &mut self.items[k].rows_mut()[s.at],
            None => &mut self.items[s.at].rows_mut()[0],
        }
    }

    fn row_in(&self, section: Option<usize>, at: usize) -> Option<&Row> {
        match section {
            Some(k) => self.items[k].rows().get(at),
            None => match self.items.get(at) {
                Some(Item::Row(r)) => Some(r),
                _ => None,
            },
        }
    }

    fn remove_row(&mut self, s: Spot) -> Row {
        match s.section {
            Some(k) => match &mut self.items[k] {
                Item::Section(sec) => sec.rows.remove(s.at),
                Item::Row(_) => panic!("a spot's section is a section"),
            },
            None => match self.items.remove(s.at) {
                Item::Row(r) => r,
                Item::Section(_) => panic!("a loose spot names a row"),
            },
        }
    }

    fn insert_row(&mut self, s: Spot, row: Row) -> Spot {
        match s.section {
            Some(k) => {
                let Item::Section(sec) = &mut self.items[k] else { panic!("a spot's section is a section") };
                let at = s.at.min(sec.rows.len());
                sec.rows.insert(at, row);
                Spot { section: Some(k), at }
            }
            None => {
                let at = s.at.min(self.items.len());
                self.items.insert(at, Item::Row(row));
                Spot { section: None, at }
            }
        }
    }

    fn section_index(&self, id: &str) -> Option<usize> {
        self.items.iter().position(|i| matches!(i, Item::Section(s) if s.id == id))
    }

    fn section_id(&self, s: Spot) -> Option<String> {
        s.section.map(|k| self.items[k].id().to_string())
    }
}
```

`top_place` is where a loose row comes back when the section it was in
has gone (`reopen`): right after the last loose row, or first if there
is none. A new lane does not go there (D217): `push` puts it first.

```rust
impl Navigator {
    fn top_place(&self) -> Spot {
        let at = self.items.iter().rposition(|i| matches!(i, Item::Row(_))).map_or(0, |i| i + 1);
        Spot { section: None, at }
    }
}
```

The pane names a row's place by its index among all the rows it draws, in
the list's order (`move_row` and `move_out`, below). `flat_place` turns
such an index `to` into a place in a section (`Some`, its place in the
list) or in the list (`None`), counted in the list as it is now: in a
section, the index clamped to the section's own rows, so a row dropped
past them stays at their first or last place; in the list, before the
first item that starts at `to` or later, so a loose row dropped among a
section's rows goes after the section, and one dropped where an empty
section is goes before it.

```rust
impl Navigator {
    fn flat_place(&self, section: Option<usize>, to: usize) -> Spot {
        match section {
            Some(k) => {
                let before: usize = self.items[..k].iter().map(|i| i.rows().len()).sum();
                let len = self.items[k].rows().len();
                Spot { section: Some(k), at: to.clamp(before, before + len) - before }
            }
            None => {
                let (mut at, mut start) = (0, 0);
                for item in &self.items {
                    if start >= to {
                        break;
                    }
                    at += 1;
                    start += item.rows().len();
                }
                Spot { section: None, at }
            }
        }
    }
}
```

`walkable` is the rows Next row and Previous row step through, the rows
the pane draws, in the list's order: every row but those of a collapsed
section, except the row `shown` (the selected row, which the pane draws
under its collapsed header).

```rust
impl Navigator {
    fn walkable(&self, shown: Option<&str>) -> Vec<&Row> {
        self.items
            .iter()
            .flat_map(|i| {
                let hidden = matches!(i, Item::Section(s) if s.collapsed);
                i.rows().iter().filter(move |r| !hidden || Some(r.id.as_str()) == shown)
            })
            .collect()
    }
}
```

### Selecting and clicking

`select` shows a row, with the focus on its first page, and says whether
the row exists. `select_page` shows a row with the focus on one of its
pages, the page whose pill was pressed (D176, F14), and says whether that
page is in that row: a pill drawn from a row that has changed since asks
for nothing. `click` moves the focus to the place clicked; `refocus`
then brings a place past the row's last page back to the last, so a click
the row has no page for leaves nothing behind to decide the focus later.
A row in a collapsed section can be selected; collapsing a section leaves
the selection where it is, the row drawn under the header while it stays
selected. `choose` is the pane's select and press (`main.md`, "Messages from the
pane"): `select_page` with a page, `select` without, saying whether the
row (or the page in it) is unknown, the selection was so already
(`Same`: a press's release names what its press chose), or it changed.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Chosen {
    Unknown,
    Same,
    Changed,
}
```

```rust
impl Navigator {
    pub fn select(&mut self, row: &str) -> bool {
        let known = self.spot(row).is_some();
        if known {
            self.selected = Some((row.to_string(), 0));
        }
        known
    }

    pub fn select_page(&mut self, row: &str, page: &str) -> bool {
        let Some(at) = self.spot(row).and_then(|s| self.row(s).place_of(page)) else {
            return false;
        };
        self.selected = Some((row.to_string(), at));
        true
    }

    pub fn choose(&mut self, row: &str, page: Option<&str>) -> Chosen {
        let before = self.selected.clone();
        let known = match page {
            Some(page) => self.select_page(row, page),
            None => self.select(row),
        };
        if !known {
            Chosen::Unknown
        } else if self.selected == before {
            Chosen::Same
        } else {
            Chosen::Changed
        }
    }

    pub fn click(&mut self, at: usize) {
        if let Some((_, focus)) = &mut self.selected {
            *focus = at;
        }
        self.refocus();
    }
}
```

### New, Open Terminal and a typed URL

New adds a launcher row (D118), and Open Terminal a terminal's
(`new_terminal`, D289; its shell starts when main builds its view). A
typed URL with a row selected replaces the focused page with a web page
of that URL, keeping its id so its view and its place stay, and with an
empty title until the engine reports one. Typed over the launcher, that
makes the launcher's row the page typed. With nothing selected it adds a
page row. All three add a single row the same way (`push`): a loose row
first in the list, before any section (D217), selected and focused, and
return its page's id. `typed` returns the id of the page the URL went
to, so main knows which view to load it in. The page's id is taken
first, then the row's.

`back_to_launcher` is the way back: a web page typed on the launcher whose
first load failed is the launcher again when the user leaves its error
page with Back (D174, `main.md`, "Refused addresses"), keeping its id and
its place, with no address. Only a web page can go back; anything else is
left as it is and the call reports false.

```rust
impl Navigator {
    pub fn new_launcher(&mut self) -> String {
        self.push(Kind::Launcher, "")
    }

    pub fn new_terminal(&mut self) -> String {
        self.push(Kind::Terminal, "")
    }

    pub fn back_to_launcher(&mut self, id: &str) -> bool {
        match self.page_mut(id) {
            Some(p) if p.kind == Kind::Page => {
                *p = Page { id: p.id.clone(), title: String::new(), url: String::new(), kind: Kind::Launcher, zoom: None };
                true
            }
            _ => false,
        }
    }

    pub fn typed(&mut self, url: &str) -> String {
        let Some((s, at)) = self.focus_at() else { return self.push(Kind::Page, url) };
        let p = &mut self.row_mut(s).pages[at];
        *p = Page { id: p.id.clone(), title: String::new(), url: url.to_string(), kind: Kind::Page, zoom: p.zoom };
        p.id.clone()
    }

    fn push(&mut self, kind: Kind, url: &str) -> String {
        let page = self.new_id();
        let id = self.new_id();
        let p = Page { id: page.clone(), title: String::new(), url: url.to_string(), kind, zoom: None };
        let place = Spot { section: None, at: 0 };
        self.insert_row(place, Row::lone(id.clone(), p));
        self.selected = Some((id, 0));
        page
    }
}
```

### Home

What home is (D169): the launcher, or an address the user set, D180's
Home address (`Settings::home`, under "The settings"), which the settings
panel takes only once it passes the address field's checks
(`home_setting`). `home_address` is the one place main asks what home is,
given the setting: the launcher while it is empty, and the address
otherwise. An address as home is opened as one typed in the field is,
over the active viewer, with its checks again (`main.md`, "The browser's
commands", `go_home`): from a page, a terminal or the launcher alike;
New is still the launcher (D169: Home isn't New).

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Home {
    Launcher,
    Address(String),
}

pub fn home_address(home: &str) -> Home {
    if home.is_empty() { Home::Launcher } else { Home::Address(home.to_string()) }
}
```

`Ui::can_go_home` is whether Home has something to do, the one rule the
bar's Home button and the Mac's Home menu item both follow: there is an
active viewer, and it isn't home already. While home is the launcher
that is any focused page but the launcher, and the launcher too while an
error page shows over its slot (`refused`, a refused address typed in
its field): that isn't home, and Home clears it back to the launcher.
While home is an address, it is any focused page: Home opens the address
there, as typed, which a browser's Home does even on its home page. With
nothing selected there is nothing to turn into home, error page or
not.

```rust
impl Ui {
    pub fn can_go_home(&self, refused: bool) -> bool {
        self.rows.focused_page().is_some_and(|p| refused || !p.is_launcher() || home_address(&self.settings.home) != Home::Launcher)
    }
}
```

### New pages from a page

A new page a page opens (D126) goes in a new single row right after the
row of the page that opened it, its opener, in the same section or loose
as the opener's is, and is shown at once: selected and focused. A new
page gets its view before main knows where it goes, so its id is taken
first, from `ids`, and given to `open_after` later; the row's id is taken
then. The opener is kept in `openers`, for `close_itself`. `open_after`
returns false, changing nothing, if the opener is gone.

```rust
impl Navigator {
    pub fn ids(&self) -> Ids {
        self.next.clone()
    }

    pub fn open_after(&mut self, opener: &str, page: String, url: &str) -> bool {
        let Some(s) = self.spot_of(opener) else { return false };
        let id = self.new_id();
        self.openers.insert(page.clone(), opener.to_string());
        let p = Page { id: page, title: String::new(), url: url.to_string(), kind: Kind::Page, zoom: None };
        self.insert_row(Spot { at: s.at + 1, ..s }, Row::lone(id.clone(), p));
        self.selected = Some((id, 0));
        true
    }
}
```

`dropped` opens what was dropped on the launcher `id` (D143): the first URL
in the launcher's place, which becomes a web page, keeping its id and its
place, as `typed` does over the launcher, and each of the others in a new single row of its own,
right after the launcher's row and in the order given, beside it in its
section or loose as it is. The new rows take their ids as `push` does,
page first. The selection
stays where it was, on the launcher's row if that was selected, so the
first URL is the one shown. Only the launcher takes a drop: any other page,
or no URL at all, is left as it is and the call reports false. Checking
the URLs is main's, as for a typed address.

```rust
impl Navigator {
    pub fn dropped(&mut self, id: &str, urls: &[String]) -> bool {
        let Some((first, rest)) = urls.split_first() else { return false };
        match self.page_mut(id) {
            Some(p) if p.is_launcher() => {
                p.url = first.clone();
                p.kind = Kind::Page;
            }
            _ => return false,
        }
        let s = self.spot_of(id).expect("the launcher's row exists");
        for (n, url) in rest.iter().enumerate() {
            let page = Page { id: self.new_id(), title: String::new(), url: url.clone(), kind: Kind::Page, zoom: None };
            let row = Row::lone(self.new_id(), page);
            self.insert_row(Spot { at: s.at + 1 + n, ..s }, row);
        }
        true
    }
}
```

`fill` is `dropped` for a lane (M6 T36): an item opened from the pane's
History or Favorites tab, one page or a favorite lane of two or three,
is opened in a new lane that New made (`new_launcher`), so it is placed
as New places a lane, and never replaces one open already. The first
URL takes the launcher's place, as in `dropped`, and the others join
its row after it, in the order given, each with a new id: one lane,
not a lane each. At most `MAX_PAGES` are taken, the rest left out, so
the row is never over full. Only the launcher can be filled; any other
page, or no URL, is left as it is and the call reports false. Checking
the URLs is main's, as for a typed address.

```rust
impl Navigator {
    pub fn fill(&mut self, id: &str, urls: &[String]) -> bool {
        let Some((first, rest)) = urls.split_first() else { return false };
        match self.page_mut(id) {
            Some(p) if p.is_launcher() => {
                p.url = first.clone();
                p.kind = Kind::Page;
            }
            _ => return false,
        }
        let s = self.spot_of(id).expect("the launcher's row exists");
        for url in rest.iter().take(MAX_PAGES - 1) {
            let page = Page { id: self.new_id(), title: String::new(), url: url.clone(), kind: Kind::Page, zoom: None };
            let r = self.row_mut(s);
            let at = r.pages.len();
            r.insert_page(at, page);
        }
        true
    }
}
```

`place_lane` is a lane favorite opened from a launcher row (M6 T48):
opening a lane opens it in the launcher's place. The row keeps its id
and its place, in its section or loose as it is. The lane's pages take
the launcher's place in the row, in order, starting at the launcher's
index: its own page keeps its id and takes the first address, as in
`fill`, and the others are inserted right after it, each a new id. Only
as many fit in the room left, `MAX_PAGES` minus the row's other pages;
the addresses beyond that are left out. The row stays selected and the
first placed page, at the launcher's index, is focused. Only a launcher,
and only with an address: anything else is left as it is and the call
reports false. Checking the addresses is main's, as for a typed address.

```rust
impl Navigator {
    pub fn place_lane(&mut self, id: &str, urls: &[String]) -> bool {
        let Some((first, rest)) = urls.split_first() else { return false };
        let Some(s) = self.spot_of(id) else { return false };
        let row = self.row(s).id.clone();
        let at = self.row(s).place_of(id).expect("the launcher is in its row");
        match self.page_mut(id) {
            Some(p) if p.is_launcher() => {
                p.url = first.clone();
                p.kind = Kind::Page;
            }
            _ => return false,
        }
        let others = self.row(s).pages.len() - 1;
        let room = MAX_PAGES.saturating_sub(others).saturating_sub(1);
        for (n, url) in rest.iter().take(room).enumerate() {
            let page = Page { id: self.new_id(), title: String::new(), url: url.clone(), kind: Kind::Page, zoom: None };
            self.row_mut(s).insert_page(at + 1 + n, page);
        }
        self.selected = Some((row, at));
        true
    }
}
```

### Rearranging and closing

The pane's drag names the place a row or a new row drops at by a section
and a place among its rows, or `None` and a place among the list's items
(`move_row_to` and `move_out_to`; `assets/chrome/pane.html`), which is how
a row goes into a section, out of one, or from one to another. `move_row`
and `move_out` name it instead by an index among all the rows, in the
list's order, counted in the list as it is after the row moved leaves it,
and keep the row where it is, in its section or loose (`flat_place`): the
pane's messages by index (`move`, `move-out`), which the tests' scripted
steps send.

`move_row` puts a row at index `to` among the rows after the move, kept
within its section or the loose rows, and `move_row_to` puts it at place
`at` of `section`'s rows, or of the list's items for `None`, clamped to
the last place there; an unknown section is refused. The selection names
the row by id, so it follows the row, and the row keeps its split.

```rust
impl Navigator {
    pub fn move_row(&mut self, row: &str, to: usize) -> bool {
        let Some(s) = self.spot(row) else { return false };
        let section = self.section_id(s);
        let r = self.remove_row(s);
        let k = section.map(|id| self.section_index(&id).expect("the row's section stays"));
        let place = self.flat_place(k, to);
        self.insert_row(place, r);
        true
    }

    pub fn move_row_to(&mut self, row: &str, section: Option<&str>, at: usize) -> bool {
        let Some(s) = self.spot(row) else { return false };
        if section.is_some_and(|id| self.section_index(id).is_none()) {
            return false;
        }
        let r = self.remove_row(s);
        let k = section.map(|id| self.section_index(id).expect("the section is there"));
        self.insert_row(Spot { section: k, at }, r);
        true
    }
}
```

`move_page` puts a page at place `at` of `row`, counted in the row as it
ends up and clamped to its last place, as `move_row`'s place is. In its
own row that reorders the row (D178), and a full row may reorder; a single
row's page is already at every place its row has, so it stays where it is,
and the call changes nothing. Into another row it joins it (D179), wherever
the two rows are, in a section or loose, and is refused into a full row (a
full row only offers the gaps above and below it, as a new row) and with
an unknown page or row. The page leaves its old row, and a row it leaves
empty goes; the row joined is found again by its id after that. Both
rows' splits are evened, as any change to a row's pages evens it. The
page moved takes the focus when it lands in the selected row, and also
when it leaves the selected row empty, which then selects the row it
joined; a page leaving the selected row otherwise leaves the row selected,
its focus as `take` leaves it.

`move_out` takes a page out of its row into a new row of its own at index
`to` among the rows, counted as it ends up and kept within the old row's
section or the loose rows; `move_out_to` puts the new row at place `at` of
`section`, or of the list for `None`, and refuses an unknown section. The
new row has a new id (D179). The old row keeps its other pages, in order,
and its id. A page alone in its row is already a row of its own, so its
row moves as `move_row` or `move_row_to` would move it, keeping its id: a
lone page dropped beside its own row changes nothing. The selection stays
on the row it was on either way, since a row is selected by its id.

```rust
impl Navigator {
    pub fn move_page(&mut self, page: &str, into_row: &str, at: usize) -> bool {
        let (Some(from), Some(into)) = (self.spot_of(page), self.spot(into_row)) else { return false };
        let own = from == into;
        if !own && self.row(into).pages.len() >= MAX_PAGES {
            return false;
        }
        if own && self.row(into).pages.len() == 1 {
            return true;
        }
        let left_empty = self.is_selected(&self.row(from).id) && self.row(from).pages.len() == 1;
        let selected = self.is_selected(into_row) || left_empty;
        let (p, _) = self.take(from, page);
        let into = self.spot(into_row).expect("the row joined is still there");
        let at = self.row_mut(into).insert_page(at, p);
        if selected {
            self.selected = Some((into_row.to_string(), at));
        }
        self.refocus();
        true
    }

    pub fn move_out(&mut self, page: &str, to: usize) -> bool {
        let Some(from) = self.spot_of(page) else { return false };
        if self.row(from).pages.len() == 1 {
            let row = self.row(from).id.clone();
            return self.move_row(&row, to);
        }
        let section = self.section_id(from);
        let (p, _) = self.take(from, page);
        let k = section.map(|id| self.section_index(&id).expect("the row's section stays"));
        let place = self.flat_place(k, to);
        let row = Row::lone(self.new_id(), p);
        self.insert_row(place, row);
        self.refocus();
        true
    }

    pub fn move_out_to(&mut self, page: &str, section: Option<&str>, at: usize) -> bool {
        let Some(from) = self.spot_of(page) else { return false };
        if section.is_some_and(|id| self.section_index(id).is_none()) {
            return false;
        }
        if self.row(from).pages.len() == 1 {
            let row = self.row(from).id.clone();
            return self.move_row_to(&row, section, at);
        }
        let (p, _) = self.take(from, page);
        let k = section.map(|id| self.section_index(id).expect("the section is there"));
        let row = Row::lone(self.new_id(), p);
        self.insert_row(Spot { section: k, at }, row);
        self.refocus();
        true
    }
}
```

`apply_drop` makes the move a drag's release sends (`PaneMessage::is_drop`),
as main does when the drop comes, and says whether it was made; any other
message is no drop, and changes nothing. A lane added from History or
Favorites (`AddLane`, D218) is one of those drops. The new row is not
selected, so the release loads nothing. The preview's trial then selects
that new row, and its pages, which have no views, are the placeholder
cards D211 already draws. A drag's
preview (S4) is the same call made on a `trial`: a copy of the navigator
that shares nothing with it, its ids counted from where the navigator's
are but on a counter of its own, so a new row the preview makes takes no
id from the navigator. What the viewers show during a drag is then what
the drop will make, by the very rules the drop is made by, except the
lane added from History or Favorites: the trial selects that row so its
cards are drawn, and the drop leaves it unselected (D218). The copy keeps
no openers and nothing to reopen, which no drop reads.

```rust
impl Navigator {
    pub fn apply_drop(&mut self, message: &PaneMessage) -> bool {
        match message {
            PaneMessage::Move { row, to } => self.move_row(row, *to),
            PaneMessage::MovePage { page, row, at } => self.move_page(page, row, *at),
            PaneMessage::MoveOut { page, to } => self.move_out(page, *to),
            PaneMessage::MoveTo { row, section, at } => self.move_row_to(row, section.as_deref(), *at),
            PaneMessage::MoveOutTo { page, section, at } => self.move_out_to(page, section.as_deref(), *at),
            PaneMessage::MoveSection { list: SectionList::Open, section, at } => self.move_section(section, *at),
            PaneMessage::MoveSection { .. } => false,
            PaneMessage::AddLane { urls, titles, section, at } => {
                let pages: Vec<(String, String)> = urls.iter().cloned().zip(titles.iter().cloned()).collect();
                self.add_unloaded(section.as_deref(), *at, &pages)
            }
            _ => false,
        }
    }

    pub fn trial(&self) -> Navigator {
        Navigator {
            items: self.items.clone(),
            selected: self.selected.clone(),
            pane: self.pane,
            tab: self.tab,
            frame: self.frame,
            trusted: self.trusted,
            openers: std::collections::HashMap::new(),
            reopenable: Vec::new(),
            next: Ids(std::rc::Rc::new(std::cell::Cell::new(self.next.0.get()))),
        }
    }
}
```

Closing removes a page, and with it a row left empty. If that row was
the selected one, `close` selects its neighbour (Q27): the row that took
its place, the next, or, if it was the last, the one before it, among the
rows Next row walks from it (`walkable`, the closed row among them, as
the pane drew it), so a collapsed section's rows are passed over, its own
included: a row closed under a collapsed section's header goes to the
next row drawn, not to a hidden row of its section; with none of those
left, nothing, the empty view (D54: no row the pane draws), rather than a
row hidden in a collapsed section. (A row closed while not selected
needn't be drawn: it counts as drawn for the walk, which then only
leaves the selection alone.)
`close_itself` is a
page closing itself
(`window.close()`, main's `page_closed`): the same, except that a new
page from a page selects its opener's row, focused on the opener, if the
opener is still in the rows. A user's close (`close`) and a shell's end
go to the neighbour: what the user closed isn't where they came from. A
close of a row that wasn't selected leaves the selection alone, so a
pop-up closing itself in the background takes nothing from the row the
user is on; and a pop-up moved into another row that closes itself
leaves the selection on that row, on a page left in it, since the row
doesn't go. However a page closes, its entry in `openers` goes with it,
so the map holds only pages still in the rows. A user's close keeps a web
page for Reopen closed row first (`keep_closed`, under "The keys'
operations"); a page closing itself isn't kept.

`take` takes a page out of the row at a spot, for moving and closing: the
pages after it move up a place, the row's split is evened, and from a
single-page row the row goes; a section it leaves empty stays. If the row
is selected, the focus keeps to its page: on a page after the one taken it
moves up with it, and on the page taken it stays at that place, which is
now the next page's, or past the last, which `refocus` then brings back to
the last (as a close leaves it, Q27, within the row). It returns the page
and whether the row went; nothing else works that out.

```rust
impl Navigator {
    pub fn close(&mut self, page: &str) -> bool {
        if let Some(s) = self.spot_of(page) {
            self.keep_closed(s, page);
        }
        self.closed(page, None)
    }

    pub fn close_itself(&mut self, page: &str) -> bool {
        let opener = self.openers.get(page).cloned();
        self.closed(page, opener.as_deref())
    }

    fn closed(&mut self, page: &str, opener: Option<&str>) -> bool {
        let Some(s) = self.spot_of(page) else { return false };
        let row = self.row(s).id.clone();
        let was_selected = self.is_selected(&row);
        let i = self.walkable(Some(&row)).iter().position(|r| r.id == row).expect("the row shown is walked");
        let (_, gone) = self.take(s, page);
        self.openers.remove(page);
        if was_selected && gone {
            let to_opener = opener.and_then(|o| {
                let r = self.row(self.spot_of(o)?);
                Some((r.id.clone(), r.place_of(o)?))
            });
            let rows = self.walkable(None);
            let neighbour = rows.get(i).or(rows.last()).map(|r| (r.id.clone(), 0));
            self.selected = to_opener.or(neighbour);
        }
        self.refocus();
        true
    }

    fn take(&mut self, s: Spot, page: &str) -> (Page, bool) {
        let k = self.row(s).place_of(page).expect("the page is in its row");
        let id = self.row(s).id.clone();
        if let Some((row, at)) = &mut self.selected {
            if *row == id && *at > k {
                *at -= 1;
            }
        }
        let r = self.row_mut(s);
        let p = r.remove_page(k);
        let gone = r.pages.is_empty();
        if gone {
            self.remove_row(s);
        }
        (p, gone)
    }
}
```

### Sections

`new_section` makes an empty section named `name`, bounded as a title is (`bounded_name`),
at place `at` of the list's items, clamped to the end, and gives its id,
a new one from the same counter as rows' and pages'. It starts open.
`rename_section` names a section again, bounded the same way, and
`set_collapsed` collapses or opens it; both say whether anything changed,
as `set_title` does, so an unknown section, or the name or state it
already has, is no change. A name may be empty: the pane decides how to
show one.

`delete_section` takes a section out of the list and puts its rows in its
place, as loose rows, in its order: deleting a section closes nothing,
and the selection, the focus and each row's split stay. `move_section`
puts a section at place `to` of the list's items after the move, clamped
to the last place, with its rows. `delete_section` and `move_section`
each answer false for an id that isn't a section's, and true when the
section is there. `move_section` answers true even for a move to the
place it already occupies.

The list work is one implementation, which the favorites' sections use
too (`Favorites::new_section`, under "The favorites"): `insert_clamped`
puts an item at a place clamped to the end; `rename_held` and
`collapse_held` set a name, bounded as a title is, or a collapsed flag,
and say whether it changed; `put_children` puts a section's children
back in its place, in their order; `relocate` moves an item to a place
in the list after it was taken out, and says whether that place differs;
`renew_blank_or_seen` gives a new id to one that is empty or repeats one
already kept, the first holder keeping its id. The two lists differ only
in what a section holds and in what `move_section` answers.

```rust
fn insert_clamped<T>(items: &mut Vec<T>, at: usize, item: T) {
    items.insert(at.min(items.len()), item);
}

fn rename_held(name: &mut String, next: &str) -> bool {
    let next = bounded_name(next);
    if *name == next {
        return false;
    }
    *name = next;
    true
}

fn collapse_held(collapsed: &mut bool, next: bool) -> bool {
    if *collapsed == next {
        return false;
    }
    *collapsed = next;
    true
}

fn put_children<T>(items: &mut Vec<T>, at: usize, children: impl IntoIterator<Item = T>) {
    items.splice(at..at, children);
}

fn relocate<T>(items: &mut Vec<T>, from: usize, to: usize) -> bool {
    let item = items.remove(from);
    let to = to.min(items.len());
    let changed = to != from;
    items.insert(to, item);
    changed
}

fn renew_blank_or_seen(id: &mut String, seen: &mut std::collections::HashSet<String>, next: &Ids) {
    if id.is_empty() || !seen.insert(id.clone()) {
        *id = next.take();
    }
}
```

```rust
impl Navigator {
    pub fn new_section(&mut self, at: usize, name: &str) -> String {
        let id = self.new_id();
        let section = Section { id: id.clone(), name: bounded_name(name), collapsed: false, rows: Vec::new() };
        insert_clamped(&mut self.items, at, Item::Section(section));
        id
    }

    pub fn rename_section(&mut self, id: &str, name: &str) -> bool {
        self.section_mut(id).is_some_and(|s| rename_held(&mut s.name, name))
    }

    pub fn set_collapsed(&mut self, id: &str, collapsed: bool) -> bool {
        self.section_mut(id).is_some_and(|s| collapse_held(&mut s.collapsed, collapsed))
    }

    pub fn delete_section(&mut self, id: &str) -> bool {
        let Some(k) = self.section_index(id) else { return false };
        let Item::Section(s) = self.items.remove(k) else { unreachable!("found as a section") };
        put_children(&mut self.items, k, s.rows.into_iter().map(Item::Row));
        true
    }

    pub fn move_section(&mut self, id: &str, to: usize) -> bool {
        let Some(k) = self.section_index(id) else { return false };
        relocate(&mut self.items, k, to);
        true
    }

    fn section_mut(&mut self, id: &str) -> Option<&mut Section> {
        self.items.iter_mut().find_map(|i| match i {
            Item::Section(s) if s.id == id => Some(s),
            _ => None,
        })
    }
}
```

### The keys' operations

The browser's keys (D166, "The keys" below) act on the rows through four
operations of their own.

`select_next` is Next row (`forward`) and Previous row: the row after or
before the selected one, among the rows it walks (`walkable`: the rows
the pane draws, in the list's order, a collapsed section's passed over
but for the selected row, so from that row it leaves the section),
wrapping round at either end, as tabs do; with nothing
selected, the first row or the last of them. The focus goes to the row's
first page, as `select` puts it. It says whether the selection changed:
with one row to walk, or none at all, there is nowhere to go.

```rust
impl Navigator {
    pub fn select_next(&mut self, forward: bool) -> bool {
        let rows = self.walkable(self.selected());
        let n = rows.len();
        if n == 0 {
            return false;
        }
        let to = match self.selected().and_then(|s| rows.iter().position(|r| r.id == s)) {
            Some(i) if forward => (i + 1) % n,
            Some(i) => (i + n - 1) % n,
            None if forward => 0,
            None => n - 1,
        };
        let id = rows[to].id.clone();
        if self.selected() == Some(id.as_str()) {
            return false;
        }
        self.selected = Some((id, 0));
        true
    }
}
```

Reopen closed row brings back the last web page the user closed. Each
user's close of a web page with an address (`close`, never `close_itself`:
a page that closed itself wasn't closed by the user) is kept in `reopenable`:
the page, the row it was in, its place there, that row's section (if it
was in one) and the row's place there or in the list. Terminals and
launchers aren't kept: a terminal's shell can't come back, and a launcher
holds nothing. Nor is a new document (W5, `markdown::new_document`): its
text goes with its last page (`main.md`, `prune_docs`), and reopening it
would show an empty page where the user had written; nor a page's source
(`markdown::source_page`), whose text goes with its page too
(`markdown::made_this_run` asks for both). Only the last `REOPEN_DEPTH` are kept, in memory only, as
browsers keep a short list of closed tabs; they are never saved.

```rust
pub const REOPEN_DEPTH: usize = 10;

#[derive(Debug, Clone)]
struct ClosedPage {
    page: Page,
    row: String,
    at: usize,
    section: Option<String>,
    place: usize,
}
```

`reopen` takes the last one kept. It comes back as a new page with a new
id (its old id may be named still by a view's late events), with its
address and title, at the default zoom as a new page is: into the row it left, at its old place (clamped), if
that row is still there with room; into a new row right after that row if
it is there but full; and if it has gone, into a new row at the row's old
place (clamped) in its section, if that is still there, or in the list if
it was loose, and after the last loose row (`top_place`) if its section
has gone. It is selected and focused, as a reopened tab is shown. The
page's id is taken first, then a new row's. `can_reopen` says whether any
is kept, and `next_reopen` is the id the next one to come back had, so
main can carry what it holds of that page (its mark, `judged`) to the
new id.

```rust
impl Navigator {
    pub fn can_reopen(&self) -> bool {
        !self.reopenable.is_empty()
    }

    pub fn next_reopen(&self) -> Option<&str> {
        self.reopenable.last().map(|c| c.page.id.as_str())
    }

    pub fn reopen(&mut self) -> Option<String> {
        let c = self.reopenable.pop()?;
        let id = self.new_id();
        let page = Page { id: id.clone(), zoom: None, ..c.page };
        match self.spot(&c.row) {
            Some(s) if self.row(s).pages.len() < MAX_PAGES => {
                let at = self.row_mut(s).insert_page(c.at, page);
                self.selected = Some((c.row, at));
            }
            there => {
                let place = match (there, c.section) {
                    (Some(s), _) => Spot { at: s.at + 1, ..s },
                    (None, None) => Spot { section: None, at: c.place },
                    (None, Some(sec)) => match self.section_index(&sec) {
                        Some(k) => Spot { section: Some(k), at: c.place },
                        None => self.top_place(),
                    },
                };
                let row = self.new_id();
                self.insert_row(place, Row::lone(row.clone(), page));
                self.selected = Some((row, 0));
            }
        }
        Some(id)
    }

    fn keep_closed(&mut self, s: Spot, page: &str) {
        let row = self.row(s);
        let Some(at) = row.place_of(page) else { return };
        let p = &row.pages[at];
        if p.kind != Kind::Page || p.url.is_empty() || crate::viewer::markdown::made_this_run(&p.url) {
            return;
        }
        let kept = ClosedPage { page: p.clone(), row: row.id.clone(), at, section: self.section_id(s), place: s.at };
        if self.reopenable.len() == REOPEN_DEPTH {
            self.reopenable.remove(0);
        }
        self.reopenable.push(kept);
    }
}
```

`home` is Home (D169): the page `id`, a web page or a terminal, becomes
the launcher in its place, keeping its id and its row, as an address
typed over the launcher keeps it the other way. The launcher is left as it is, and
the call reports false. It is what Home does while home is the launcher
(`home_address`, under "Home"); an address as home is opened instead.

```rust
impl Navigator {
    pub fn home(&mut self, id: &str) -> bool {
        match self.page_mut(id) {
            Some(p) if !p.is_launcher() => {
                *p = Page { id: p.id.clone(), title: String::new(), url: String::new(), kind: Kind::Launcher, zoom: None };
                true
            }
            _ => false,
        }
    }
}
```

`open_behind` is a link opened without going to it, by a middle click or a
Ctrl/⌘-click (D166, D126, D218): a new web page of `url` in a single row
after the opener's row, beside it in its section or loose as it is, and
after the rows the opener has already opened right after it, so a run of
such clicks keeps their order. Nothing else changes, the selection and
the focus included, so the row waits, with no view, until the user
selects it (D201, D218: the same unloaded row a relaunch keeps, not a
second kind of waiting). Its title is the link's text when the click
carried any (`bounded_title`), and empty when it didn't, so the pill
shows that text until the page loads and reports its own. The page is
recorded as opened by its opener (`openers`), as a page's new page is.
It gives the new page's id, taken before the row's, or none if the
opener is gone.

```rust
impl Navigator {
    pub fn open_behind(&mut self, opener: &str, url: &str, title: &str) -> Option<String> {
        let s = self.spot_of(opener)?;
        let mut to = s.at + 1;
        while self
            .row_in(s.section, to)
            .is_some_and(|r| r.pages.iter().any(|p| self.openers.get(&p.id).is_some_and(|o| o == opener)))
        {
            to += 1;
        }
        let page = self.new_id();
        let row = self.new_id();
        self.openers.insert(page.clone(), opener.to_string());
        let p = Page { id: page.clone(), title: bounded_title(title), url: url.to_string(), kind: Kind::Page, zoom: None };
        self.insert_row(Spot { at: to, ..s }, Row::lone(row, p));
        Some(page)
    }
}
```

`name_behind` gives a link's text that arrived after its row was made
(`LinkLabel`, `main.md`) to the pages `opener` opened behind with that
address and no title yet, and to no other: a page another view opened,
or one the user typed, keeps its own name, since the text came from
`opener`'s page and is about its link. A page `loaded` says has a view is
skipped too: its own title is on its way. It says whether any title
changed; an empty text changes nothing.

```rust
impl Navigator {
    pub fn name_behind(&mut self, opener: &str, url: &str, title: &str, loaded: impl Fn(&str) -> bool) -> bool {
        let title = bounded_title(title);
        if title.is_empty() {
            return false;
        }
        let ids: Vec<String> = self
            .all()
            .flat_map(|r| &r.pages)
            .filter(|p| p.url == url && p.title.is_empty() && !loaded(&p.id))
            .filter(|p| self.openers.get(&p.id).is_some_and(|o| o == opener))
            .map(|p| p.id.clone())
            .collect();
        let mut changed = false;
        for id in ids {
            changed |= self.set_title(&id, &title);
        }
        changed
    }
}
```

`add_unloaded` is a lane dropped in from History or Favorites (D218): one
web page, or a lane favorite's pages in order, up to `MAX_PAGES`, put at
`at` in `section` (or in the list, when `section` is none) and not
selected. Each page keeps the title it had in that list. Nothing is
opened, so the lane waits as a link opened behind does, and loads only
when the user selects it (D201). An unknown section, no pages, more than
`MAX_PAGES`, or an empty address or one longer than a URL is kept, adds
nothing.

```rust
impl Navigator {
    pub fn add_unloaded(&mut self, section: Option<&str>, at: usize, pages: &[(String, String)]) -> bool {
        if pages.is_empty() || pages.len() > MAX_PAGES {
            return false;
        }
        if pages.iter().any(|(url, _)| url.is_empty() || url.len() > MAX_URL) {
            return false;
        }
        if section.is_some_and(|id| self.section_index(id).is_none()) {
            return false;
        }
        let k = section.map(|id| self.section_index(id).expect("the section was just found"));
        let row_pages = pages
            .iter()
            .map(|(url, title)| Page {
                id: self.new_id(),
                title: bounded_title(title),
                url: url.clone(),
                kind: Kind::Page,
                zoom: None,
            })
            .collect();
        let row = Row { id: self.new_id(), dividers: Vec::new(), pages: row_pages };
        self.insert_row(Spot { section: k, at }, row);
        true
    }
}
```

### The focus rule

After any change to the rows or the focus, `refocus` applies the focus rule
in one place: a selected row that has gone leaves nothing selected (the
operations that remove a row choose another first, as `close` does), and a
focus past the selected row's last page is on its last. So the selected row
always exists and the focus always names one of its pages, which
`focus_at` relies on; a single row's focus is its first place.
`focus_at` gives the selected row's spot and the focused place in the
row, for the operations that act on the focused page.

```rust
impl Navigator {
    fn refocus(&mut self) {
        self.selected = self.selected.take().and_then(|(row, at)| {
            let last = self.row(self.spot(&row)?).pages.len() - 1;
            Some((row, at.min(last)))
        });
    }

    fn focus_at(&self) -> Option<(Spot, usize)> {
        let (row, at) = self.selected.as_ref()?;
        Some((self.spot(row).expect("the selected row exists"), *at))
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

A new id is `e` and the next number, for rows, pages and sections alike.
An id is
valid only while its number has at most nine digits, so it is the highest
loaded id that decides how far new ids stay valid; a file whose highest id
leaves no room for a new row's two ids is refused when it is read
(`continues`, under the file below, B12). Every operation finds rows and
pages by id: a row's spot by its id, the spot of the row holding a page,
and whether a row is the selected one.

```rust
impl Navigator {
    fn new_id(&mut self) -> String {
        self.next.take()
    }

    fn is_selected(&self, row: &str) -> bool {
        self.selected.as_ref().is_some_and(|(s, _)| s == row)
    }
}
```

### Titles and URLs

A page's title and URL come from the page, through its view, so both are
bounded before they are kept, here and in the history ("The history"). A
title is trimmed and kept to 200 characters, counted as characters so
cutting never splits one (`bounded_title`). A section's name, which the
user gives, is bounded the same way, as it is set and as it is read, and
trimmed again after the cut (`bounded_name`), so that bounding a name
twice, once as it is set and again as the file is read, gives the same
name: a name cut just after a space would otherwise lose the space at the
next launch.

```rust
pub const MAX_TITLE_CHARS: usize = 200;

pub fn bounded_title(title: &str) -> String {
    title.trim().chars().take(MAX_TITLE_CHARS).collect()
}

pub fn bounded_name(name: &str) -> String {
    bounded_title(name).trim_end().to_string()
}
```

A URL is kept to 8 KiB, counted in bytes. The same number bounds the URL
a typed or dropped address makes, once normalized (`user_address`, below).

```rust
pub const MAX_URL: usize = 8 * 1024;
```

Both setters return whether anything changed, which main uses to know the
pane needs its state again. An unknown id is no change. A URL over the limit is
refused whole, not cut, and the page keeps its old one. So is an empty URL:
a page that has an address keeps it. A title is trimmed
and cut before it is compared, so a long title that keeps arriving counts as
changed only once. One that is empty after trimming means the page has
no title, and the pane then shows the page's detail line in its place,
as a browser's tab shows the address of a page with no title. When a
blank title is given is main's: WebKit blanks the title at every commit,
so main gives a blank one only once the page is found to have none, its
load over, or when the page blanks its own (`title_changed`, `main.md`). Both
find the page with an id, at any place of any row, with `page_mut`.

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
        let title = bounded_title(title);
        match self.page_mut(id) {
            Some(p) if p.title != title => {
                p.title = title;
                true
            }
            _ => false,
        }
    }

    fn page_mut(&mut self, id: &str) -> Option<&mut Page> {
        self.all_mut().flat_map(|r| &mut r.pages).find(|p| p.id == id)
    }
}
```

`same_site` says whether two addresses are of one site, for whether a
page keeps its old title through a navigation (`main.md`,
`title_changed`): the same scheme, host and port, the URL standard's
origin. Addresses with no such origin (`data:`, `about:blank`, `file:`,
one that doesn't parse) are each a site of their own, so a page going to
or from one keeps nothing.

```rust
pub fn same_site(a: &str, b: &str) -> bool {
    match (Url::parse(a), Url::parse(b)) {
        (Ok(a), Ok(b)) => a.origin().is_tuple() && a.origin() == b.origin(),
        _ => false,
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
it isn't an address. It only shapes an address. Whether other text is a
search is `search_or_address` (D215), under "Searching from the address field".

This function only shapes the text. It doesn't decide whether the URL may be
loaded: a scheme is kept as typed, and a URL with credentials is kept with
them, because the request policy (D9, D20) decides on those itself, and when
it refuses, the navigation bar tells the user why.

It reads as these steps. Surrounding whitespace is trimmed, and text that is
empty, or has whitespace inside it, is not an address. Text that starts
with a scheme is parsed as it is, and returned in the parser's standard
form. Text without one is parsed as if it followed `http://`, to read its
host the way the engine would; text that doesn't parse that way, has no
host, or doesn't look like an address, is not one, unless it carries
credentials (`user:pass@host`): that is an address whatever its host
looks like, so the policy refuses it for its credentials (D20) rather
than it being searched. Then the scheme is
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
    if !has_credentials(&local) && !looks_like_host(input, &host) {
        return None;
    }
    if crate::viewer::is_local_network(&host) {
        return Some(local.to_string());
    }
    Url::parse(&format!("https://{input}")).ok().map(|u| u.to_string())
}
```

A link dragged from one of the browser's web pages onto the launcher, or
onto the address field (M5 T12), may
not be a `file:`, `data:` or `blob:` address (D147): a page mustn't steer
the user into opening their own files, or content it made, with a typed
address's standing. Nor may it be a new document's (`mako-new:`, W5),
which only the browser's New Document makes, or a page's source's
(`mako-source:`), which only Show Page Source makes: so a page's link to one
opened behind (`main.md`, `open_behind`), or dragged (`main.md`,
`refused_from_page`, which asks of the text as the page gave it, before
`mako-new:1` could become `http://mako-new:1/`), opens nothing. `page_may_hand` says whether a page may hand the launcher or the bar an
address (one `normalize_input` gave, so its scheme is in lower case).
Drops from outside the browser and typed addresses aren't asked.

```rust
pub fn page_may_hand(url: &str) -> bool {
    !["file:", "data:", "blob:", "mako-new:", "mako-source:"].iter().any(|s| url.starts_with(s))
}
```

A link the user opens behind, by a middle click or a Ctrl/⌘-click, is the
user's own action (D126, D166), not the page steering, so it opens
behind what a click would open in the page's place, under the same
rules (the Human, 2026-12-05 06:47; D147 stays for drags):
`opens_behind_from` says whether `page`'s link to `url`, already allowed
by the navigation policy, may make a waiting lane. A `file:` address may
from a local (`file:`) page, whose click opens it in place; never from a
web page, whose click WebKit doesn't follow to a `file:` address: a web
page's `file:` link opened behind reaches the browser instead as the
user's own click, reported by the anchoring script, and asks first, as
its plain click does (`main.md`, `web_file_link`). A
`data:`, `blob:` or `javascript:` address never may: in a lane of its
own it would load with a typed address's standing, away from the page
that made it. Nor may a `file:` address whose path hides a slash behind
its encoding (`%2F` or `%5C`, in any case: `hides_a_slash`): decoded, its
folder is another than the one its spelling names, which is how such a
link could pass as one of the page's folder.

```rust
fn hides_a_slash(url: &str) -> bool {
    let path = url.split(['?', '#']).next().unwrap_or(url).to_ascii_lowercase();
    path.contains("%2f") || path.contains("%5c")
}
```

```rust
pub fn opens_behind_from(page: &str, url: &str) -> bool {
    if url.starts_with("javascript:") || (url.starts_with("file:") && hides_a_slash(url)) {
        return false;
    }
    page_may_hand(url) || (url.starts_with("file:") && page.starts_with("file:"))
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

- its host is an IPv6 address, which the parser reads only from brackets,
  so it was typed as one; or
- no label is empty or starts or ends with `-`, and
  - for an IPv4 host, it was typed as exactly four numbers;
  - for a name, it is a loopback name (by `viewer::is_loopback`), a single
    label typed with a port (an intranet name such as `nas:8080`), or it
    has more than one label and some letter in it.

So a single word such as `hello`, or an intranet name such as `router`, is
not an address when typed alone; it has to be typed with a port or a
scheme. An IPv6 host is decided by its type alone, so its labels and port,
as typed, are never read.

```rust
fn looks_like_host(input: &str, host: &Host<&str>) -> bool {
    let loopback = crate::viewer::is_loopback(host);
    let (typed_host, with_port) = typed_host(input);
    let labels: Vec<&str> = typed_host.trim_end_matches('.').split('.').collect();
    let well_formed = !labels.iter().any(|l| l.is_empty() || l.starts_with('-') || l.ends_with('-'));
    match host {
        Host::Ipv6(_) => true,
        Host::Ipv4(_) => {
            well_formed && labels.len() == 4 && labels.iter().all(|l| l.chars().all(|c| c.is_ascii_digit()))
        }
        Host::Domain(_) => {
            well_formed
                && (loopback
                    || (labels.len() == 1 && with_port)
                    || (labels.len() > 1 && labels.iter().any(|l| l.chars().any(|c| c.is_ascii_alphabetic()))))
        }
    }
}
```

The host as typed: the typed authority, after its last `@`, and without its
port, noting whether one was typed. It is read only for an IPv4 host or a
name (an IPv6 host's colons would read as a port, but nothing reads them).
The `@` is searched for only in
the authority, so in `a.example/@evil.example` the typed host is
`a.example`, and the text after the `@` is only a path. The URL parser,
given `http://` and the same text, ends the host at the same characters, a
`\` included, so the host checked here is the host the parsed URL has: in
`a.example\@evil.example` both are `a.example`.

```rust
fn typed_host(input: &str) -> (&str, bool) {
    let authority = typed_authority(input);
    let typed_host = authority.rsplit_once('@').map_or(authority, |(_, h)| h);
    (typed_host.split(':').next().unwrap_or(""), typed_host.contains(':'))
}
```

Whether a parsed URL carries credentials: a user name, a password, or
both.

```rust
fn has_credentials(url: &Url) -> bool {
    !url.username().is_empty() || url.password().is_some()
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
    let Some(host_start) = host_in_text(url, host, parsed.scheme()) else { return whole() };
    let (domain_start, domain_end) = emphasized(&parsed, host, host_start);
    Display {
        before: url[..domain_start].to_string(),
        domain: url[domain_start..domain_end].to_string(),
        after: url[domain_end..].to_string(),
    }
}
```

Where the parsed host starts in the URL's text: after `scheme://`, inside
the authority, and after the last `@`, so
that a name before an `@` (`https://bank.example@evil.example/`) is never
taken for the host. The authority ends where the parser ends it: at the
first `/`, `?` or `#`, and, in a special scheme (`http`, `https`, `ws`,
`wss`, `ftp`, `file`), also at the first `\`, which the parser reads there
as a `/` (B26). So in `https://b\@ab.example/` the host is `b`, and the
`ab.example` after the `\` is path, as the typed-address check also reads
it (`typed_authority`). In any other scheme a `\` is an ordinary
character of the authority. The search ignores ASCII letter case; lowercasing ASCII
doesn't change byte lengths, so a position found in the lowercased text is
valid in the original. It finds nothing when the URL has no `://`, or when
the parsed host isn't in the text as written, which can happen if the
parser rewrote it (for example a Unicode name into its ASCII form).

```rust
fn host_in_text(url: &str, host: &str, scheme: &str) -> Option<usize> {
    const SPECIAL: &[&str] = &["http", "https", "ws", "wss", "ftp", "file"];
    let scheme_end = url.find("://")? + 3;
    let rest = &url[scheme_end..];
    let end = if SPECIAL.contains(&scheme) { rest.find(['/', '\\', '?', '#']) } else { rest.find(['/', '?', '#']) };
    let authority = &rest[..end.unwrap_or(rest.len())];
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
the selection or one of its dividers changes, and moves the views to match.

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

What the content area holds: no row, a single page, or a split of two or
three. A selected row shows one page full width, or its pages side by side
in their order, the first on the left (D37, D177). With no row selected
there are no content views, and the empty view shows (D54). A split's
`edges` are where its dividers are, left to right, one fewer than its
pages: each the share, from the left, of the width the pages have between
them (the area less the dividers) that lies left of it. So a pair's one
edge is its left page's share, and dragging one divider changes only its
own edge, leaving the others' pages where they are. A row's edges start in
equal shares (D39, D177: `equal_edges`, under "The UI's state"), and any
values, even NaN, are accepted and clamped when laid out.

```rust
#[derive(Clone, Debug, PartialEq)]
pub enum Content {
    None,
    Single,
    Split { edges: Vec<f64> },
}
```

An arrangement is a rectangle for every view on screen:

- `bar`: the navigation bar, a trusted view.
- `pane`: the menu pane, or `None` when it is closed. A closed pane takes no
  space and leaves no edge or strip on screen (D14), so there is no
  rectangle to give it; main hides the pane's view instead.
- `area`: the whole content area, where the empty view shows when nothing
  is selected.
- `pages` and `dividers`: the views placed in the area, the shown pages in
  their order, and the dividers between them, left to right, one fewer: one
  page and no divider for a single page, and none for no row. Pages not
  shown are not laid out here; main moves them off the window.
- `find`: the find bar (D139), a trusted view of its own over the top
  right of the page it finds in, left of the right pane where that would
  cover it, or `None` while it is closed (`find_bar_beside`, under "Find,
  zoom and printing").
- `popup`: the ☰ menu, Clear Browsing Data… or Keyboard Shortcuts
  (D180), whichever is open, in a trusted view of its own over the
  others, or `None` while none is (`popup_panel`, under "The keys").
- `suggest`: the list under the address field (D216), a trusted view of
  its own over the page, or `None` while the field has no typed text.
  It is placed under the field (`suggest_panel`) and never takes the
  keyboard: the keys stay in the field.
- `notices`: the right pane, its tabs Notices and Downloads (the Human,
  2026-12-04 and 2026-12-05), a trusted view of its own at the window's
  right edge, from the bar's bottom to the
  window's, or `None` while it is closed. It floats over the right edge
  of the page area, as the panels do (`notices_panel`): it never pushes
  or narrows the pages, whether or not the Sidebar is open.

```rust
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Arrangement {
    pub bar: Rect,
    pub pane: Option<Rect>,
    pub area: Rect,
    pub pages: Vec<Rect>,
    pub dividers: Vec<Rect>,
    pub find: Option<Rect>,
    pub popup: Option<Rect>,
    pub suggest: Option<Rect>,
    pub notices: Option<Rect>,
}
```

`arrange` is what main calls. The bar spans the full width at the top.
Everything below the bar is split between the pane, if open, on the left,
and the content area, which takes all that remains. So the views never
overlap, and together they cover the window exactly: the bar's height plus
the area's height is the window's height, and the pane's width plus the
area's width is the window's width. Then the views are placed in the area:
a single page fills it, and a split is divided by `split_area`. The panels
and the right pane are the exception, over the others, and `arrange`
gives them no place: the UI's `layout` does, while one is open.

A window smaller than the minimum is laid out as if it were the minimum. The
views then extend past the window's edge and are clipped, which is better
than the alternative: the subtractions below would otherwise underflow, and
the content view could be given a zero size. This relies on the minimum
being larger than the fixed sizes it is reduced by: `MIN_HEIGHT` must exceed
`BAR_HEIGHT`, and `MIN_WIDTH` must exceed `PANE_WIDTH` with room to spare
for a usable page (300 pixels at the minimum width, D198).

```rust
pub fn arrange(window_width: u32, window_height: u32, pane_open: bool, content: Content) -> Arrangement {
    let width = window_width.max(MIN_WIDTH);
    let height = window_height.max(MIN_HEIGHT);
    let below = height - BAR_HEIGHT;
    let pane_width = if pane_open { PANE_WIDTH } else { 0 };
    let area = Rect { x: pane_width, y: BAR_HEIGHT, width: width - pane_width, height: below };
    let (pages, dividers) = match content {
        Content::None => (Vec::new(), Vec::new()),
        Content::Single => (vec![area], Vec::new()),
        Content::Split { edges } => split_area(area, &edges),
    };
    let pane = pane_open.then_some(Rect { x: 0, y: BAR_HEIGHT, width: PANE_WIDTH, height: below });
    let bar = Rect { x: 0, y: 0, width, height: BAR_HEIGHT };
    Arrangement { bar, pane, area, pages, dividers, find: None, popup: None, suggest: None, notices: None }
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

The bar's buttons are 34 px wide with a 4 px gap between two
(`BUTTON_STEP`, a button and the gap before the next), inside the bar's
own padding, `BAR_INSET` at each end (the `nav` rule in
`assets/chrome/index.html`). The ☰ menu drops from a button by these
(`popup_panel`, under "The keys").

```rust
pub const BAR_INSET: u32 = 8;
pub const BUTTON_STEP: u32 = 38;
```

The suggestion list (D216) is a view of the browser's own over the page
(as the ☰ menu is), placed under the address field, and only while the
user is typing. The field's left edge is the bar's padding, six buttons
and the gaps before it, plus the field's own margin
(`assets/chrome/index.html`: padding 8, button 34, gap 4, margin 4):
`FIELD_X`. Three buttons follow it (the shield, ☰ or the gear, and the
right pane's button), so `FIELD_RIGHT` is the inset on its right. The
list is that wide, its top the bar's bottom, and `SUGGEST_HEIGHT` tall,
which is eight rows and still fits below the bar at the minimum height.
Its height is fixed, not its rows': a view can't be shorter than what
it would grow to without a message from its page first. Nothing is
fetched to fill it.

```rust
pub const FIELD_X: u32 = 240;
pub const FIELD_RIGHT: u32 = 126;
pub const SUGGEST_HEIGHT: u32 = 256;
pub const SUGGEST_LIMIT: usize = 8;

pub fn suggest_panel(window_width: u32) -> Rect {
    let width = window_width.max(MIN_WIDTH);
    Rect { x: FIELD_X, y: BAR_HEIGHT, width: width - FIELD_X - FIELD_RIGHT, height: SUGGEST_HEIGHT }
}
```

When open, the menu pane is a fixed-width column on the left, below the bar.
Its width is fixed: it doesn't grow with the window, so a wider window gives
all its extra width to the content. It is 300 pixels (D181), so the pills
of a row of three have room.

```rust
pub const PANE_WIDTH: u32 = 300;
```

The right pane (the Human, 2026-12-04, as the notice pane; 2026-12-05,
with Downloads as its second tab) is the Sidebar's width, at the
window's right edge, below the bar and as tall as the Sidebar
(`notices_panel`). It floats over the page area as the panels do (the
Human, 2026-12-04): the pages keep their places whether it is open or
not, so opening it moves no page, and a page under it is covered, not
narrowed. Its size is the same on either tab; a downloads list longer
than it scrolls inside it. At the minimum width with the Sidebar open
(D198: 600 pixels), it covers all of the page area; its button, or
Escape, closes it again. It is placed by the
window's size alone, laid out as the minimum for a smaller window, like
everything else.

```rust
pub const NOTICES_WIDTH: u32 = PANE_WIDTH;

pub fn notices_panel(window_width: u32, window_height: u32) -> Rect {
    let width = window_width.max(MIN_WIDTH);
    let height = window_height.max(MIN_HEIGHT);
    Rect { x: width - NOTICES_WIDTH, y: BAR_HEIGHT, width: NOTICES_WIDTH, height: height - BAR_HEIGHT }
}
```

The Settings window (D198 as the Human amended it, 2026-11-25: a window
of its own, as Safari's, in place of a panel under the bar) is one view
filling a window (`assets/chrome/settings.html`), which is sized here
(`settings_size`). Its settings are in two tabs (the Human, 2026-12-05):
a row of tabs at its top, `SETTINGS_TABS` tall, General and Trust, and
under it the shown tab's panel, `SETTINGS_PADDING` above and below its
groups, each group a `SETTINGS_HEADING` for its small label and its
rows. General's panel holds General, a `SETTINGS_ROW` for each of Home
address, Downloads folder, Default zoom and Appearance; Develop, one
for Show Develop menu; and last Terminal, one for Shell, one for Font
(the family's list and the size's beside it, on one row), and on the
Mac only one for Option as Meta. Terminal shows only while Show Develop
menu is on (D289), below the toggle, so the toggle stays where it is as
Terminal comes and goes, and General's panel is measured with it shown,
so turning the setting on or off never changes the window's size either
(D242).
Trust's holds Trust, one for its
note, one for At launch and one for each member of the trust switch
(`MEMBERS`), then Block lists, `SETTINGS_LISTS_ROW` for their check,
whose time goes under its button. The window is `SETTINGS_WIDTH` wide
and as tall as the tab row and the taller panel (General's with
Terminal shown, on both systems: 446 high on Linux and 490 on the Mac,
the Mac's title bar besides; Trust's is 430), so either panel fits
without scrolling and choosing a tab never changes the window's size
(a settings window that keeps its size from tab to tab is the familiar
kind; the Agent's choice, not checked against any one app). The
page's CSS gives the same sizes. The window is this size on every
screen, and a screen with less room than that cuts its bottom off,
since only its place is put on a screen (`settings_frame`), not its
size. The window isn't
resizable, as Safari's Settings isn't: its size is its content's, and a
bigger window would only show empty ground. It has no heading inside:
its title bar says Settings, as Safari's does. A notice (a Home address
refused, a folder that can't take downloads, a Shell refused) makes its row taller, and
the panel then scrolls inside.

```rust
pub const SETTINGS_WIDTH: u32 = 400;
pub const SETTINGS_ROW: u32 = 44;
pub const SETTINGS_LISTS_ROW: u32 = 56;
pub const SETTINGS_PADDING: u32 = 8;
pub const SETTINGS_HEADING: u32 = 28;
pub const SETTINGS_TABS: u32 = 38;

pub fn settings_size(system: System) -> (u32, u32) {
    let terminal = u32::from(system == System::Mac);
    let panel = |groups: u32, rows: u32, lists: u32| {
        SETTINGS_PADDING + groups * SETTINGS_HEADING + rows * SETTINGS_ROW + lists * SETTINGS_LISTS_ROW + SETTINGS_PADDING
    };
    let general = panel(3, 4 + 2 + terminal + 1, 0);
    let trust = panel(2, 2 + MEMBERS.len() as u32, 1);
    (SETTINGS_WIDTH, SETTINGS_TABS + general.max(trust))
}
```

Where the window opens (`settings_frame`), in logical pixels, each
window's own, so two screens at different scales can't put it in the
wrong place: the first time, in the middle of the browser's window,
outer frame on outer frame (the browser's outer corner and size, and
the Settings window's outer size, its title bar included where the
system draws one), as GNOME puts a window over the one it belongs to
and AppKit's `center` puts a new one; from then on, where it was when
it last closed (`remembered`). Either way it is then put on a screen
there is now (`on_screen`, given the current screens, as the browser's own window is
at launch),
so a screen unplugged since, or a browser window mostly off its
screen, can't leave it where it can't be seen. A browser window
smaller than it gives it a corner left of or above the browser's.

```rust
pub fn settings_frame(remembered: Option<Frame>, main: Frame, size: (u32, u32), screens: &[Frame]) -> Frame {
    let half = |outer: u32, inner: u32| (i64::from(outer) - i64::from(inner)) / 2;
    let fit = |v: i64| v.clamp(i64::from(i32::MIN), i64::from(i32::MAX)) as i32;
    let centred = Frame {
        x: fit(i64::from(main.x) + half(main.width, size.0)),
        y: fit(i64::from(main.y) + half(main.height, size.1)),
        width: size.0,
        height: size.1,
    };
    on_screen(remembered.map_or(centred, |r| Frame { width: size.0, height: size.1, ..r }), screens)
}
```

Which of the browser's own windows has the keyboard for a command
(`KeyWindows`) is the Settings window and its folder chooser. Each is
followed from its own report, never inferred from another's. The
Settings window reports gaining and losing the keyboard (tao's
`Focused`, from AppKit's `windowDidBecomeKey:` and
`windowDidResignKey:` on the Mac, GTK's focus on Linux). The folder
chooser is marked up from its showing to its answer (`chooser`), since
it is no window of tao's. While the chooser is up the Settings window
reports it has lost the keyboard: on the Mac a sheet becomes the key
window and its parent resigns key (AppKit's documented behaviour of
sheets; tao passes `windowDidResignKey:` on as `Focused(false)`, its
`window_delegate.rs`), and on Linux the chooser is a dialog window of
its own (seen under Xvfb). So the chooser counts as Settings'. The
browser's window reports gaining and losing the keyboard too (main,
`window-focused`), and losing it says nothing of where it went: to
Settings, or to its print sheet, the About panel, or another app. A
command doesn't read that. It acts on the browser unless Settings, or
its chooser, has the keyboard.

```rust
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct KeyWindows {
    pub settings: bool,
    pub chooser: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum KeyEvent {
    Settings(bool),
    Chooser(bool),
}

impl KeyWindows {
    pub fn apply(&mut self, event: KeyEvent) {
        match event {
            KeyEvent::Settings(on) => self.settings = on,
            KeyEvent::Chooser(on) => self.chooser = on,
        }
    }

    pub fn settings_key(self) -> bool {
        self.settings || self.chooser
    }
}
```

A command (a key or a menu item) that comes while the Settings window
is open and Settings has the keyboard (the window, or its chooser) goes
as the Mac's windows take it (`settings_route`):

- **Close row** closes the Settings window, as ⌘W closes Safari's
  Settings: the key window is the one a close closes. It is
  `Command::CloseRow` itself, not its key, that is judged, so no other
  command sharing a key (plain Escape is Stop on Linux) is taken for it.
  With the chooser up it does nothing (`Ignore`): Settings isn't hidden
  under a running sheet, as AppKit greys Close for a window with a
  sheet; ending the sheet first was the other way, and needs more.
- **Settings…** brings Settings to the front again (main's
  `open_settings`).
- **Every other command** acts on the browser's window, which is
  brought to the front first (and back from the Dock if minimized), so
  what is typed next goes where the command acted, as a Mac app's menu
  acts on its main window and shows it.

Otherwise (Settings closed, or the browser's window key, or the
keyboard elsewhere: the browser's print sheet, the About panel, another
app) every command acts as ever, Settings untouched. On Linux the
commands come from the browser's window's own keys and its ☰ menu, so
they act as ever there too, Close row included while the chooser is up:
that row closes a lane.

A close request on the Settings window itself (`settings_window_close`)
is its close button, the window manager's, or the page's close key.
While the folder chooser is up it does nothing, on Linux as on the Mac
(`Ignore`, which main's `close_settings` returns on): the chooser keeps
the user's attention. On Linux the chooser is GTK's dialog, transient
for the Settings window, and hiding Settings would leave that dialog up
over a hidden window. With the chooser down the window closes.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SettingsRoute {
    CloseSettings,
    Ignore,
    Act { to_front: bool },
}

pub fn settings_window_close(keys: KeyWindows) -> SettingsRoute {
    if keys.chooser {
        SettingsRoute::Ignore
    } else {
        SettingsRoute::CloseSettings
    }
}

pub fn settings_route(system: System, command: Command, settings_open: bool, keys: KeyWindows) -> SettingsRoute {
    if system == System::Linux || !settings_open || !keys.settings_key() {
        return SettingsRoute::Act { to_front: false };
    }
    if command == Command::CloseRow && settings_window_close(keys) == SettingsRoute::Ignore {
        return SettingsRoute::Ignore;
    }
    match command {
        Command::CloseRow => SettingsRoute::CloseSettings,
        Command::Settings => SettingsRoute::Act { to_front: false },
        _ => SettingsRoute::Act { to_front: true },
    }
}
```

So that Close row reaches Settings by its key whenever it would close
it, its menu item is enabled while the Settings window itself is key,
chooser down, with Settings open (`with_settings_key`, given that),
whatever the browser's window shows: greyed (nothing selected, the
launch's state), AppKit would pass ⌘W to the view instead, which no Mac
has been seen to give the page. Its title stays the same.

```rust
pub fn with_settings_key(mut items: Vec<MenuItemState>, settings_key: bool) -> Vec<MenuItemState> {
    if settings_key {
        for item in items.iter_mut().filter(|i| i.command == Command::CloseRow) {
            item.enabled = true;
        }
    }
    items
}
```

The layout is designed for windows no smaller than 600 by 320 (D198,
which made it 600 from D181's 500 for the Settings button): with the pane
open (300 wide, D181) the content keeps at least 300 pixels. At 600 the
bar's address field is narrowest: by the bar's CSS (nine 34-pixel
buttons on both systems, the right pane's button last, 4-pixel gaps,
8 pixels of padding each side and the field's own 4-pixel margins) it is
234 pixels wide, computed (the `settings` integration scenario checks
at least 190 and reports the width it measures). Main gives
the window this as its minimum size, but a minimum size is only a request
to the window system (on X11 a hint a window manager may ignore), so
`arrange` lays out any smaller window as described above rather than rely
on it.

```rust
pub const MIN_WIDTH: u32 = 600;
pub const MIN_HEIGHT: u32 = 320;
```

### A Markdown page's two views

A Markdown page (W5) has up to two views in its place, by its mode
(`Mode`): the editor's page, whose top is the Markdown bar (Edit ·
Preview, Split, Save As…; E3, E6), and the viewer's page, the preview.
`markdown_places` is where each goes in the page's place, or `None` for
one not shown: in Edit and in a split's editor, the editor fills it; in
Preview, the editor's page is cut to its bar, `MARKDOWN_BAR_HEIGHT` tall
at the top (the page then shows its bar alone, `assets/editor/editor.html`),
and the preview fills the rest; a split's preview fills it, with no bar
(E7). A place shorter than the bar gives the bar all of it. The bar's
height must agree with the page's own (`#bar`, 40 px).

```rust
pub const MARKDOWN_BAR_HEIGHT: u32 = 40;

pub fn markdown_places(place: Rect, mode: Mode) -> (Option<Rect>, Option<Rect>) {
    match mode {
        Mode::Edit | Mode::SplitEdit => (Some(place), None),
        Mode::SplitPreview => (None, Some(place)),
        Mode::Preview => {
            let bar = MARKDOWN_BAR_HEIGHT.min(place.height);
            let rest = Rect { y: place.y + bar, height: place.height - bar, ..place };
            (Some(Rect { height: bar, ..place }), Some(rest))
        }
    }
}
```

### A split and its dividers

Between each two neighbouring pages of a split is a divider, a thin native
strip that the user drags (D39, D177; spike T3).

```rust
pub const DIVIDER_WIDTH: u32 = 6;
```

Each page of a split keeps at least this width wherever the area has room
for all of them, so a drag can't squeeze a page to nothing.

```rust
pub const MIN_PAGE_WIDTH: u32 = 200;
```

`split_area` divides the area into the pages and the dividers between
them: each page, then the divider after it, left to right, from where
`page_edges` puts the pages' edges in the width they share. The pages tile
the area with the dividers, with no pixel lost. The area always has room for
the dividers, since the minimum width leaves at least 300 pixels beside the
pane.

```rust
fn split_area(area: Rect, edges: &[f64]) -> (Vec<Rect>, Vec<Rect>) {
    let n = edges.len() as u32 + 1;
    let at = page_edges(area.width - (n - 1) * DIVIDER_WIDTH, edges);
    let (mut pages, mut dividers) = (Vec::new(), Vec::new());
    for (k, ends) in (0..).zip(at.windows(2)) {
        let x = area.x + ends[0] + k * DIVIDER_WIDTH;
        let width = ends[1] - ends[0];
        pages.push(Rect { x, width, ..area });
        if k + 1 < n {
            dividers.push(Rect { x: x + width, width: DIVIDER_WIDTH, ..area });
        }
    }
    (pages, dividers)
}
```

`page_edges` gives, in the width `available` the pages share, where each
page starts, then where the last ends (`available`): one more than the
pages. Each edge between two pages is its share of the width rounded to
whole pixels, so each page ends where the next starts and none narrows as
the window widens; it is then clamped so that the page before it and every
page after it keep `MIN_PAGE_WIDTH`, from the edge before it, which was
clamped the same way, so a page can never be squeezed below the minimum
however the edges came, and a drag that would squeeze one stops there. The
float-to-integer cast saturates (NaN becomes 0, infinities the ends), so
every edge lands somewhere in range. An area too narrow for every page's
minimum is split equally instead, to within the odd pixel.

```rust
fn page_edges(available: u32, edges: &[f64]) -> Vec<u32> {
    let n = edges.len() as u32 + 1;
    let mut at = vec![0];
    for (k, edge) in (1..).zip(edges) {
        let x = if available < n * MIN_PAGE_WIDTH {
            (u64::from(available) * u64::from(k) / u64::from(n)) as u32
        } else {
            let (lo, hi) = (at[k as usize - 1] + MIN_PAGE_WIDTH, available - (n - k) * MIN_PAGE_WIDTH);
            ((edge * available as f64).round() as u32).clamp(lo, hi)
        };
        at.push(x);
    }
    at.push(available);
    at
}
```

`edge_at` turns a drag of a divider into its new edge: given the split's
`edges`, the divider dragged (0 the leftmost) and the pointer's x in window
coordinates, the edge that centres that divider on x. The page left of it
would end half a divider left of x, less the dividers before it, and that
end's share of the available width is the edge. It is clamped to where the
divider's two neighbours keep their minimum widths, from the page edges as
laid out now (`page_edges`), so the edge kept is the one on screen, the
other dividers stay where they are, and an infinite or huge x gives an end
of the range. An area too narrow for every page's minimum has no range and
is split equally whatever the edges, so it gets the divider's equal share.
Only on a NaN x, an input the wrapper never gives, is the edge NaN;
`page_edges` casts it to 0 and clamps, so the page left of the divider is
at its minimum width. The height plays no part, so any is passed to
`arrange`, and the content none. `edge_in` is the same for an area
already laid out, which the UI's `drag_divider` gives with the notice
pane open or closed.

```rust
pub fn edge_at(window_width: u32, pane_open: bool, edges: &[f64], divider: usize, x: f64) -> f64 {
    edge_in(arrange(window_width, 0, pane_open, Content::None).area, edges, divider, x)
}

fn edge_in(area: Rect, edges: &[f64], divider: usize, x: f64) -> f64 {
    let n = edges.len() as u32 + 1;
    let available = area.width - (n - 1) * DIVIDER_WIDTH;
    if available < n * MIN_PAGE_WIDTH {
        return (divider + 1) as f64 / n as f64;
    }
    let at = page_edges(available, edges);
    let (lo, hi) = (at[divider] + MIN_PAGE_WIDTH, at[divider + 2] - MIN_PAGE_WIDTH);
    let end = x - area.x as f64 - DIVIDER_WIDTH as f64 / 2.0 - (divider as u32 * DIVIDER_WIDTH) as f64;
    end.clamp(lo as f64, hi as f64) / available as f64
}
```

## The messages from the trusted views

The browser's own interface is made of web views: the navigation bar, the
rows pane, the launcher (D118), each terminal, the
Settings window's page, the popup (the ☰ menu, Clear Browsing Data… and Keyboard
Shortcuts), the find bar, the right pane (notices and downloads), the suggestion list, the error page and the placeholder cards. These trusted views talk to
Rust by posting JSON strings. This section defines the messages the bar,
the pane and the launcher may send and how they are parsed, and the first
step every view's parser takes, the terminal's included (`viewer.md`); the
others' are with their parts below (each `parse_*`); the state sent back
to them is the next section.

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
(`ready`), ask for back, forward, reload or stop, open or close the rows
pane (`toggle-pane`, from the rows-pane button), ask for a `new` row (which opens the launcher, D118;
New is the bar's, left of the address field, D171), ask for `home` (D169,
from the Home button right after Reload; it names nothing, since Home
acts on the active viewer), ask to navigate to what the user typed
(`navigate`, with the typed text as `input`, trimmed, and optionally the
field's `selection` at Return, its `start` and `end` counted in that
text's UTF-16 units and whether it is `backward`, which Rust only gives
back to the field if the leave is cancelled), or flip the trust switch
(`toggle-trust`, from the shield, D154), which names nothing. What the user
typed is not yet a URL; turning it into one is `normalize_input`'s job.
On Linux the ☰ button opens or closes the menu
(`toggle-menu`, D180), and a press anywhere else in the bar while the
menu, or a panel it opened, is open closes it (`close-popup`). On the
Mac the ☰ button opens the Settings window (`open-settings`), as
Settings… does, or brings it to the front if it is open; it has no menu
there (`MenuButton`, under "The state sent to the views"). The Settings
window's controls are its own messages ("The settings"). The
menu's items are the popup's messages, below: the bar can't choose one.
The button at the bar's right end (the Human, 2026-12-05, under "The
right pane") opens or closes the right pane (`toggle-right-pane`), which
names nothing, not even a tab: Rust chooses it (`right_button_tab`). The
notices and the downloads themselves are the right pane's messages,
below, so the bar can't act on one. The star at the field's right end (M6 T16) stars or unstars the shown page
(`toggle-favorite`), which names nothing: it acts on the active viewer,
as Home does, and only where the bar's state says the star applies
(`Ui::toggle_favorite`). While the user types in the field (D216), each
change of the text is `suggest`, with that text as `input`, a string no
longer than `MAX_URL` (an empty one closes the list; a longer one is read
as an empty one, below). The arrow keys
stay in the field and move the highlighted row (`suggest-move`, `by`
only `1` or `-1`); the bar sends them while its list is open and while
a query it sent is unanswered, since Rust takes each `suggest` before
the move after it, so a quick ↓ moves on the new list. Return after the
arrows is `suggest-open`, with the typed text (without the completion)
as `input`: Rust opens the row the arrows moved to only when its list is
for that text (`Ui::chosen_suggestion`). With no row moved, or the list
closed (text too long to be an address), it is Return on the typed
text, as `navigate`, so a stale row is never opened and the text is
never dropped. Return
while the field shows the inline completion it was sent is
`suggest-accept`, with the field's whole text as `input`: Rust opens the
completed row's stored address, as Safari and Chrome do, rather than
reading the visible text, which has lost the scheme (a `file:` address
would read as a search, `http://` as `https://`). Rust opens the row
only when that text is still the query and the completion it holds;
otherwise the text goes as `navigate` would. Any other Return opens the
field's text as `navigate`. The field says whether it holds the
keyboard (`field-focus`, `focused`: the field focused in a bar that has
the keyboard), each time that changes, so the start page's search box
can show it (D290; `main.md`, "The launcher's messages").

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
    New {},
    Home {},
    Navigate {
        input: String,
        #[serde(default)]
        selection: Option<FieldSelection>,
    },
    ToggleTrust {},
    OpenSettings {},
    ToggleMenu {},
    ClosePopup {},
    ToggleRightPane {},
    ToggleFavorite {},
    Suggest { input: String },
    SuggestMove { by: i64 },
    SuggestOpen { input: String },
    SuggestAccept { input: String },
    FieldFocus { focused: bool },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct FieldSelection {
    pub start: u32,
    pub end: u32,
    #[serde(default)]
    pub backward: bool,
}
```

The menu pane's messages are the navigator's operations: it may say it is
ready, `select` a row (as the main button goes up on it, the press not
having become a drag; on one of its pages' pills, naming that `page`
too, which then takes the focus: D176, F14), say the main button went
down on a row (`press`, naming the row and the `page` pressed as
`select` does: the row is selected then, as a browser's tab is chosen as
it is pressed, the Human's ruling S3 of 2026-11-24, and the `select` of
the release, or the drop of the drag it became, gives the page the
keyboard: `main.md`, "Messages from the pane"), `move` a row to a place in the list, move a page to
a place in a row (`move-page`: its own row, to reorder it, D178, or
another, to join it, D179), move a page out of its row into a new row at a
place in the list (`move-out`, D179), or `close` a page. Rows and pages are
named by id, and places by number, a row's in the list (`to`) or a page's
in a row (`at`), each counted as the list or the row ends up. Here an id is
only checked for its form; whether it names a row or a page is the
navigator's to say. The pane had `pair` and `unpair` messages before
(D40); they are gone with the unpair button (D179), and are refused as any
unknown message is.

The pane's drag names a row's place by its section, or none for the list
itself, and its place there (`move-to`, `move-out-to`: the navigator's
`move_row_to` and `move_out_to`), since a place among all the rows can't
say whether a row dropped just below a section goes at its end or after it,
nor name a place around an empty section. The pane sends these for every
drop into a gap; `move` and `move-out`, by an index among all the rows,
which keep a row in its own section, are still read, and are what the
tests' scripted steps send. `section` left out, or null, is the list.

The sections' own messages (M6): `new-section`, which names nothing, since
main decides its name and place (`main.md`, "Messages from the pane");
`rename-section` with its new `name`; `delete-section`; `collapse-section`,
with `collapsed`, true to collapse and false to open it; and
`move-section`, to place `at` of the list's items, counted as the list ends
up (the drag of a section by its header). Each names its list (`list`):
`open` or `favorites`. The Open list and the Favorites list give section
ids from counters of their own, so the same id in both is ordinary; main
acts on the list the message names, and a message whose list doesn't hold
the id changes nothing.

While a drag goes on, the pane says which drop it shows (`preview`, the
Human's ruling S4 of 2026-11-24): `drop` is the message its release would
send now (`move-page`, `move-to`, `move-out-to` or `move-section`; `move`
and `move-out` too, read as those are), or null where the release would
send nothing (the drag back where it started, or the pointer outside the
pane, where a release drops nothing). The viewers then show what that
drop would make (`Ui::preview_drop`, under "The UI's state"), and nothing
of the navigator changes: the drop itself, when it comes, is the change.
A press, or the drag it became, that ends with neither a `select` nor a
drop says so (`end-press`: a drag cancelled, a press released off its
row, the button lost), so main builds what is then shown, as a click
would have (`main.md`, "Messages from the pane").

The tabs' messages (M6 T36, under "The pane's History and Favorites
tabs"): `show-tab`, naming the tab the user chose; `filter`, what the
user typed in the History or the Favorites tab's field (`tab`, `text`);
`more-history`, the History list's Show more; `open-history` and
`remove-history`, naming a history item by its address and its day;
and `open-favorite`, `remove-favorite` and `move-favorite` (a
favorite's drag, to place `at` of a section's favorites, or of the
list's items when `section` is left out, counted as that list ends
up), naming a favorite by its addresses, in order (`urls`). A drop
on the Favorites tab during a drag in Open (`favorite-drop`) names the
page or the lane dropped, by its id. A drag the other way (D218), from
History or Favorites onto the Open list, between lanes or into a
section, sends `add-lane`: the item's addresses and the titles the list
showed, and the place, as `move-to` names one. Main adds that lane
unselected, and only when the list holds the item. Main adds a drop on
Favorites as a favorite and
never removes one (`Ui::favorite_drop`): a page, or a lane of one,
by the star's rule for that page, and a lane of two or three by Add
Lane to Favorites. An id the rows don't hold, or a lane holding a
terminal or the launcher, is refused. The lane's own menu sends
`command` with `toggle-lane-favorite` and that row's id, the menu bar's
item and only that command. Main runs it on the named row
(`toggle_lane_favorite_row`) and refuses an id the rows don't hold, so a
select that was refused cannot star the lane that was already selected.
The
section messages (`new-section`, `rename-section`, `delete-section`,
`collapse-section`, `move-section`) name the list they act on (`list`,
above). `clear-history`
names nothing: the History tab's Clear, after the foot has asked, empties
the history as Clear Browsing Data… does (`main.md`, `clear_history`).
Main acts on an item only if its list holds it.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum SectionList {
    Open,
    Favorites,
}

#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum PaneMessage {
    Ready {},
    Select {
        row: String,
        #[serde(default)]
        page: Option<String>,
    },
    Press {
        row: String,
        #[serde(default)]
        page: Option<String>,
    },
    Move { row: String, to: usize },
    MovePage { page: String, row: String, at: usize },
    MoveOut { page: String, to: usize },
    MoveTo {
        row: String,
        #[serde(default)]
        section: Option<String>,
        at: usize,
    },
    MoveOutTo {
        page: String,
        #[serde(default)]
        section: Option<String>,
        at: usize,
    },
    Close { page: String },
    NewSection { list: SectionList },
    RenameSection { list: SectionList, section: String, name: String },
    DeleteSection { list: SectionList, section: String },
    CollapseSection { list: SectionList, section: String, collapsed: bool },
    MoveSection { list: SectionList, section: String, at: usize },
    Preview {
        #[serde(default)]
        drop: Option<Box<PaneMessage>>,
    },
    EndPress {},
    ShowTab { tab: Tab },
    Filter { tab: Tab, text: String },
    MoreHistory {},
    OpenHistory { url: String },
    RemoveHistory { url: String, day: i64 },
    OpenFavorite { urls: Vec<String> },
    RemoveFavorite { urls: Vec<String> },
    MoveFavorite {
        urls: Vec<String>,
        #[serde(default)]
        section: Option<String>,
        at: usize,
    },
    AddLane {
        urls: Vec<String>,
        titles: Vec<String>,
        #[serde(default)]
        section: Option<String>,
        at: usize,
    },
    ClearHistory {},
    FavoriteDrop { id: String },
    Command {
        #[serde(deserialize_with = "command_by_name")]
        command: Command,
        row: String,
    },
}
```

`is_drop` says whether a message is one a drag's release sends, the only
kind a `preview` may name.

```rust
impl PaneMessage {
    pub fn is_drop(&self) -> bool {
        matches!(
            self,
            PaneMessage::Move { .. }
                | PaneMessage::MovePage { .. }
                | PaneMessage::MoveOut { .. }
                | PaneMessage::MoveTo { .. }
                | PaneMessage::MoveOutTo { .. }
                | PaneMessage::MoveSection { .. }
                | PaneMessage::AddLane { .. }
        )
    }
}
```

The launcher, the start page (D118, D290), may say it has loaded
(`ready`), or that its search box was pressed (`search`), which names
nothing: main gives the bar's address field the keyboard, so what the
user types goes to the field and never crosses this channel. It names
no page: main knows which launcher sent the message from the view it
came through. From its list
of favorites (M6 T16) it may ask to open one or to remove one. A page
is named by its address (`open-favorite`, `remove-favorite`, `url`). A
lane is named by its pages' addresses in order (`open-lane`,
`remove-lane`, `urls`). The two shapes stay apart from the pane's,
which names every favorite by `urls`. Main acts on either only if that
favorite is in the list.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum LauncherMessage {
    Ready {},
    Search {},
    OpenFavorite { url: String },
    RemoveFavorite { url: String },
    OpenLane { urls: Vec<String> },
    RemoveLane { urls: Vec<String> },
}
```

The right pane (`assets/chrome/notices.html`, under "The right pane")
may say it has loaded (`ready`); show one of its tabs (`show-tab`, `tab`
`notices` or `downloads`, as the user chose it there); answer a notice with one of its kind's
actions (`act`, the notice's `id` and the action's name, one of those
`NoticeAction` has: any other makes the message fail to parse);
acknowledge one (`acknowledge`, its `id`), or every acknowledge-only one
at once (`acknowledge-all`); choose the order (`sort`, `newest`
first or not); cancel, pause or resume a download by its id in the list
(`cancel-download`, `pause-download`, `resume-download`, D101; pausing
is macOS's); and close the pane (`close`, Escape while it has the
keyboard). A download's message holds the id's number, read as it is
parsed (`download_number`, under "The downloads list"), so main gets
only a number the list could have given. A notice's id is a number only; whether it names a notice still
open, and one of a kind that takes that answer, is the notices' to say
(`Notices::act`, `Notices::acknowledge`), so a message for a notice
already gone does nothing.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum NoticesMessage {
    Ready {},
    Act { id: u64, action: NoticeAction },
    Acknowledge { id: u64 },
    AcknowledgeAll {},
    Sort { newest: bool },
    ShowTab { tab: RightTab },
    CancelDownload {
        #[serde(deserialize_with = "download_number")]
        id: u64,
    },
    PauseDownload {
        #[serde(deserialize_with = "download_number")]
        id: u64,
    },
    ResumeDownload {
        #[serde(deserialize_with = "download_number")]
        id: u64,
    },
    Close {},
}
```

The error page (D141, `assets/error/error.html`) may only say it has
loaded (`ready`). It has nothing to ask for: Back, in the bar, is how the
user leaves it.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum ErrorPageMessage {
    Ready {},
}
```

A placeholder card (`assets/chrome/card.html`; "What the viewers show
during a drag") may only say it has loaded (`ready`), so main sends it
what it shows again.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum CardMessage {
    Ready {},
}
```

### Parsing

Every message has a size limit, checked before it is parsed, so a view can't
make Rust parse an arbitrarily large string. Messages from the browser's
own views are at most 16 KiB; a terminal's limits are the viewer's.

```rust
pub const MAX_MESSAGE_BYTES: usize = 16 * 1024;
```

Each view has its own parser, which reads the message with `parse_within`
and then adds the checks its fields need. A `navigate`'s input is an
address or not by `user_address` (below, called by main's) alone, which
bounds the URL it makes (`MAX_URL`) and answers blank or oversized text
with its notice. The suggestion list's text (D216) is bounded here, as
the string the field sends: longer than `MAX_URL` is read as an empty
one, so the list held for the shorter text before it closes and the bar
is told so (an ↑↓ and Return after it then has no row to open, and
Return is on the typed text), and an
empty one is kept so the list can close. `suggest-move` is only a step
of one row up or down.

```rust
pub fn parse(raw: &str) -> Option<ChromeMessage> {
    let message: ChromeMessage = parse_within(raw, MAX_MESSAGE_BYTES)?;
    match &message {
        ChromeMessage::Suggest { input } if input.len() > MAX_URL => Some(ChromeMessage::Suggest { input: String::new() }),
        ChromeMessage::SuggestMove { by } if *by != 1 && *by != -1 => None,
        _ => Some(message),
    }
}
```

The suggestion list (D216) has its own messages, as every view does: it may say it has loaded (`ready`), and a press on a row names
that row's place (`pick`, `index`, counted from the top, within the
eight the list holds). The bar's keys never come from this view. A
`pick` past the list's limit is dropped here; a place the list does not
currently hold is main's to ignore.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum SuggestMessage {
    Ready {},
    Pick { index: u64 },
}

pub fn parse_suggest(raw: &str) -> Option<SuggestMessage> {
    let message: SuggestMessage = parse_within(raw, MAX_MESSAGE_BYTES)?;
    match message {
        SuggestMessage::Pick { index } if index >= SUGGEST_LIMIT as u64 => None,
        other => Some(other),
    }
}
```

A pane message is dropped unless every id it carries has the form the
navigator gives ids (`valid_id`: `e` followed by a number), so it can't
carry a path or other text into Rust as an id. A section's new name is
the user's typing: it is dropped if it is longer than a name is kept
(`MAX_TITLE_CHARS` characters, which the pane's field also holds it to)
or holds a control character (a line break, say), which a one-line name
never does; otherwise the navigator bounds it as it bounds every name.
A filter is the user's typing too, held to the same: within
`MAX_TITLE_CHARS` characters, no control character, and only for the
History or the Favorites tab, which have a field. A history item's
address must be one the history records (`recorded`, within `MAX_URL`),
and a favorite's addresses ones the list could hold (`favorite_urls`),
so neither can carry a `javascript:` address, or any other text, into
Rust as one.

A pane message may also carry its number, `seq`, beside its own fields:
the pane numbers each drop it sends, and every pane state says the number
of the last one Rust has handled (`PaneState::handled`), so the pane knows
which state is the answer to its drop (`assets/chrome/pane.html`).
`parse_pane_numbered` reads the message and its number, if any; the
number is read with the message, from the same text, and the message's
own fields are read as before, `deny_unknown_fields` and all.
`parse_pane` is the message alone.

`refused_pane_seq` is the number of a numbered message the pane sent that
`parse_pane_numbered` refused (a drop with a place out of range, say): the
pane waits for the state that says its drop was handled
(`PaneState::handled`), so Rust answers a refused drop too, with that
number and its state unchanged, or the pane would wait for ever and
refuse every later drag. Only the number is read, a whole number, from a
message within the size a message may have; a message that parses, or
with no such number, has none.

```rust
#[derive(Deserialize)]
struct Numbered {
    #[serde(default)]
    seq: Option<u64>,
    #[serde(flatten)]
    message: PaneMessage,
}

pub fn parse_pane_numbered(raw: &str) -> Option<(PaneMessage, Option<u64>)> {
    let Numbered { seq, message } = parse_within(raw, MAX_MESSAGE_BYTES)?;
    let named = match &message {
        PaneMessage::RenameSection { name, .. } => {
            name.chars().count() <= MAX_TITLE_CHARS && !name.chars().any(char::is_control)
        }
        PaneMessage::Preview { drop: Some(drop) } => seq.is_none() && drop.is_drop() && drop_is_object(raw),
        PaneMessage::Preview { drop: None } | PaneMessage::EndPress {} => seq.is_none(),
        PaneMessage::Filter { tab, text } => {
            !tab.is_open() && text.chars().count() <= MAX_TITLE_CHARS && !text.chars().any(char::is_control)
        }
        PaneMessage::OpenHistory { url } | PaneMessage::RemoveHistory { url, .. } => url.len() <= MAX_URL && recorded(url),
        PaneMessage::OpenFavorite { urls } | PaneMessage::RemoveFavorite { urls } | PaneMessage::MoveFavorite { urls, .. } => {
            favorite_urls(urls)
        }
        PaneMessage::AddLane { urls, titles, .. } => {
            urls.len() == titles.len()
                && titles.iter().all(|t| t.chars().count() <= MAX_TITLE_CHARS)
                && (favorite_urls(urls) || (urls.len() == 1 && urls[0].len() <= MAX_URL && recorded(&urls[0])))
        }
        PaneMessage::Command { command, .. } => *command == Command::ToggleLaneFavorite,
        _ => true,
    };
    (named && pane_ids(&message).iter().all(|id| valid_id(id))).then_some((message, seq))
}
```

A preview's `drop` is read as the message it names, every id it carries
checked as that message's would be, and it must be one a release sends
(`is_drop`): a preview can't name a close, a select or another preview.
A preview and an `end-press` are never numbered: the pane numbers only
what Rust answers, so a numbered one is refused (and answered, by
`refused_pane_seq`, as any refused numbered message is).
It must be written as a JSON object with a string `type`, as a message
itself must (`parse_within`'s second step, which looks only at the
outside).

```rust
fn drop_is_object(raw: &str) -> bool {
    serde_json::from_str::<serde_json::Value>(raw)
        .ok()
        .is_some_and(|v| v.get("drop").and_then(|d| d.get("type")).is_some_and(serde_json::Value::is_string))
}

fn pane_ids(message: &PaneMessage) -> Vec<&String> {
    match message {
        PaneMessage::Ready {}
        | PaneMessage::NewSection { .. }
        | PaneMessage::EndPress {}
        | PaneMessage::Preview { drop: None }
        | PaneMessage::ShowTab { .. }
        | PaneMessage::Filter { .. }
        | PaneMessage::MoreHistory {}
        | PaneMessage::OpenHistory { .. }
        | PaneMessage::RemoveHistory { .. }
        | PaneMessage::OpenFavorite { .. }
        | PaneMessage::RemoveFavorite { .. }
        | PaneMessage::ClearHistory {} => vec![],
        PaneMessage::FavoriteDrop { id } | PaneMessage::Command { row: id, .. } => vec![id],
        PaneMessage::MoveFavorite { section, .. } | PaneMessage::AddLane { section, .. } => section.iter().collect(),
        PaneMessage::Preview { drop: Some(drop) } => pane_ids(drop),
        PaneMessage::Select { row, page: Some(page) } | PaneMessage::Press { row, page: Some(page) } => vec![row, page],
        PaneMessage::Select { row, page: None } | PaneMessage::Press { row, page: None } | PaneMessage::Move { row, .. } => {
            vec![row]
        }
        PaneMessage::MovePage { page, row, .. } => vec![page, row],
        PaneMessage::MoveOut { page, .. } | PaneMessage::Close { page } => vec![page],
        PaneMessage::MoveTo { row: id, section, .. } | PaneMessage::MoveOutTo { page: id, section, .. } => {
            std::iter::once(id).chain(section).collect()
        }
        PaneMessage::RenameSection { section, .. }
        | PaneMessage::DeleteSection { section, .. }
        | PaneMessage::CollapseSection { section, .. }
        | PaneMessage::MoveSection { section, .. } => vec![section],
    }
}

pub fn parse_pane(raw: &str) -> Option<PaneMessage> {
    parse_pane_numbered(raw).map(|(message, _)| message)
}

pub fn refused_pane_seq(raw: &str) -> Option<u64> {
    #[derive(Deserialize)]
    struct Seq {
        seq: u64,
    }
    if raw.len() > MAX_MESSAGE_BYTES || parse_pane_numbered(raw).is_some() {
        return None;
    }
    serde_json::from_str::<Seq>(raw).ok().map(|s| s.seq)
}
```

A launcher message is read within the same 16 KiB as the bar's and the
pane's, of its closed set, with no field beside its own. A page's
address must be one the list could hold, in its starred form
(`favorite_address`). A lane's addresses must be two or three of those
(`favorite_urls`), so a page is not sent as a lane and the pane's
`open-favorite` is not this message. A message can't carry a
`javascript:` address, or any other text, into Rust as one. Whether
that favorite is in the list is main's to ask.

```rust
pub fn parse_launcher(raw: &str) -> Option<LauncherMessage> {
    let message = parse_within(raw, MAX_MESSAGE_BYTES)?;
    match &message {
        LauncherMessage::OpenFavorite { url } | LauncherMessage::RemoveFavorite { url } => {
            (favorite_address(url).as_deref() == Some(url.as_str())).then_some(message)
        }
        LauncherMessage::OpenLane { urls } | LauncherMessage::RemoveLane { urls } => {
            (favorite_urls(urls) && urls.len() >= 2).then_some(message)
        }
        LauncherMessage::Ready {} | LauncherMessage::Search {} => Some(message),
    }
}
```

The error page's one message is read the same way, and so is a card's,
and the right pane's, whose fields serde checks as they are read (a
download's id by `download_number`).

```rust
pub fn parse_notices(raw: &str) -> Option<NoticesMessage> {
    parse_within(raw, MAX_MESSAGE_BYTES)
}

pub fn parse_error_page(raw: &str) -> Option<ErrorPageMessage> {
    parse_within(raw, MAX_MESSAGE_BYTES)
}

pub fn parse_card(raw: &str) -> Option<CardMessage> {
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
- `bell` is what the bell at the bar's right end, the right pane's
  button, shows (`BellState`, under "The notices"): how many notices are
  open, which its badge counts and its name says, whether the right pane
  is open, the newest notice, which the bar's live region reads out once
  as it comes, and the downloads' progress (under "The right pane").
  No notice is ever in the address field (D141).
- `pane_open` is whether the menu pane is open.
- `terminal` is set when the focused page is a terminal, so there is no
  address to display: the field shows the terminal's icon, "Terminal" and
  `folder`, the folder its shell started in (D176), as `folder_shown`
  writes it. `folder` is empty for any other kind. The bar's kind icon
  (D176) is the terminal's when `terminal` is set, the launcher's when
  `empty_page` is, and the globe otherwise: so with nothing selected
  (`nothing_shown`) the bar shows the launcher's, and it shows the globe
  while an error page shows (`refused`), even over a terminal or the
  launcher, since neither flag is set then.
- `empty_page` is set when the focused page is the launcher (D118), or no
  row is selected, since the empty view shows the launcher (D54 as the
  Human ruled it on 2026-11-24; `main.md`, "The launcher"), so the
  address field asks for an address.
- `nothing_shown` is set when no row is selected, the empty view (D54): the
  address field asks for an address, with a hint.
- `trusted` is the trust switch (D154), which the shield right of the
  address field shows (D171), whatever is focused. The shield never
  hides and is never greyed out (D121, D154).
- `shield` is the shield's label and tooltip (`shield_label`): what a
  click does, and, while any member of the switch is fixed in Settings
  (`Settings::trust` not every member following), that some are, so
  the shield doesn't claim what a fixed member doesn't do. Its icon is
  the switch's only.
- `refused` is set when the focused page, or the empty view, shows the
  error page (D141): `url` is then the address that was refused, which the
  field keeps, Back goes back from it where something was there before
  (`can_go_back`), and there is nothing to go forward to.
- `can_go_home` is set when Home (D169) has something to do
  (`Ui::can_go_home`, below, which the Mac's Home menu item asks too).
  The Home button is greyed otherwise, never hidden (D121).
- `can_reload` is set when that error page is a failed load's (D174),
  which Reload tries again, as other browsers' Reload does on their error
  pages; a refused address's has nothing to reload. Main sets it only for
  a failed load's error page, and the bar's page reads it only while
  `refused` is set: a page's own Reload it judges by its address.
- `starrable` is set when the star at the address field's right (M6 T16,
  "The favorites") applies: the active viewer is a web page whose shown
  address can be starred (`favorite_address`): not a terminal, the
  launcher, the empty view or an error page, nor a
  `data:` or `about:` page. The star is greyed otherwise, never hidden
  (D121's rule). `starred` is set when that address is in the favorites,
  and the star is filled.
- `markdown` is set when the active viewer is a Markdown page (`main.md`,
  "A Markdown page"): `url` is then its file's `file:` address, which
  the field shows and Reload reads again, as a web page's; find, zoom and
  printing don't act on it (`menu_items`); it can be starred, as its
  lane can from the pane. The bar's page isn't sent it.
- `menu_button` is what the bar's last button (☰ on Linux, the gear on the Mac) does on this system
  (`menu_button`, below), and the name and tooltip it has for it. It is
  the system's, so it never changes in a run.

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
    pub bell: BellState,
    pub pane_open: bool,
    pub terminal: bool,
    pub folder: String,
    pub empty_page: bool,
    pub nothing_shown: bool,
    pub trusted: bool,
    pub shield: String,
    pub refused: bool,
    pub can_go_home: bool,
    pub can_reload: bool,
    pub starrable: bool,
    pub starred: bool,
    pub menu_button: MenuButtonState,
    #[serde(skip)]
    pub markdown: bool,
    #[serde(skip)]
    pub markdown_mode: Option<Mode>,
}
```

`shield_label` is the shield's words. With every member following the
switch they are as ever: untrusted, the switch blocks, and a click trusts
the web; trusted, a click blocks again. With any member fixed, the
switch alone no longer says what is blocked or kept, so the words name
it by the switch ("Untrusted", "Trusted", without "Blocking" or "block",
which a fixed blocking would make false) and add that some trust
settings are fixed in Settings.

```rust
pub fn shield_label(trusted: bool, fixed: bool) -> String {
    match (trusted, fixed) {
        (false, false) => "Blocking: click to trust the web".to_string(),
        (true, false) => "Trusted: click to block again".to_string(),
        (false, true) => "Untrusted: click to trust the web. Some trust settings are fixed in Settings".to_string(),
        (true, true) => "Trusted: click to stop trusting the web. Some trust settings are fixed in Settings".to_string(),
    }
}
```

The bar's last button is in the same place on both systems, and works as
each system expects (the Human, 2026-11-24). On Linux, which has no menu
bar, it is ☰ and opens the ☰ menu (D180), whose Settings… opens the
Settings window (D198, a window since the Human's ruling of 2026-11-25).
On the Mac the menus are the menu bar's, so the button opens no menu: it
shows the gear (`assets/chrome/icons/gear-a.svg`) and opens the Settings
window directly, or brings it to the front, as Settings… does (Safari's
Settings… only shows its window); its name is Settings, and its tooltip
gives Settings…'s key as the Mac writes it (`key_label`: "Settings (⌘,)").
The menu bar's Settings… and ⌘, open the same window. `menu_button` says
which, for a system, and `takes` which of the bar's messages that allows:
the button's message the other system's button sends is refused (main
asks before it acts), so the Mac has no ☰ menu and Linux's ☰ button opens
no Settings by itself. Linux keeps ☰; the gear is the Mac's drawing of
the same button.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum MenuButton {
    Menu,
    Settings,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct MenuButtonState {
    pub opens: MenuButton,
    pub label: &'static str,
    pub title: String,
}

pub fn menu_button(system: System) -> MenuButton {
    match system {
        System::Mac => MenuButton::Settings,
        System::Linux => MenuButton::Menu,
    }
}

pub fn menu_button_state(system: System) -> MenuButtonState {
    match menu_button(system) {
        MenuButton::Menu => MenuButtonState { opens: MenuButton::Menu, label: "Menu", title: "Menu".to_string() },
        MenuButton::Settings => {
            let key = chord(system, Command::Settings).map(|c| format!(" ({})", key_label(system, c))).unwrap_or_default();
            MenuButtonState { opens: MenuButton::Settings, label: "Settings", title: format!("Settings{key}") }
        }
    }
}

impl MenuButton {
    pub fn takes(self, message: &ChromeMessage) -> bool {
        match message {
            ChromeMessage::ToggleMenu {} => self == MenuButton::Menu,
            ChromeMessage::OpenSettings {} => self == MenuButton::Settings,
            _ => true,
        }
    }
}
```

### The notices

A notice tells the user something happened that they didn't see happen:
an address refused where no error page shows, a shell that ended with an
error, a launch that started untrusted because its setting couldn't be
read. Every notice is in the right pane's Notices tab (the Human,
2026-12-04 and 2026-12-05), our own trusted view floating over the right
edge of the page area, which the bell at the bar's right end opens and
closes (`assets/chrome/notices.html`, `index.html`; its place is
`notices_panel`; "The right pane", below).
Nothing is ever shown in the address field (D141), and nothing hides by
itself: there are no timers (D57). A notice stays until one of three
things:

- it is **answered**: one of its kind's actions is taken (`act`);
- it is **acknowledged**: a notice that needs no answer (an
  *acknowledge-only* one) is dismissed by its ✓, or with every other such
  one by Acknowledge All (`acknowledge`, `acknowledge_all`);
- its **condition no longer holds**: a kind that tells of a state, not of
  an event, declares the state that keeps it relevant, and it goes when
  that state ends, however it ended (`relevant`, `prune`).

What a notice can be is a closed set, here in Rust (`NoticeKind`): its
title (the collapsed line), its details, its actions (none for an
acknowledge-only kind) and its condition. A later feature adds a kind.
The pane is sent each notice's id, its text, its time and its buttons,
and sends back only an id, with an action's name (`act`) or none
(`acknowledge`), or nothing at all (`acknowledge-all`, `sort`, `close`); Rust acts
only on a notice still open, and only with an action its kind has. The
messages come only from the right pane's own view, whose page is ours
(level 1, D106), so neither a web page nor another of our views can send
them.

Today's kinds:

- **`TrustAtLaunch`**: the `trust-at-launch` setting couldn't be read
  (`SettingsRead::launch_unread`), so Mako started untrusted. It needs an
  answer: **Trust now** flips the switch as the shield does, and only
  from untrusted, so it never takes trust away; **Settings** opens the
  Settings window. Its condition: still untrusted, and At launch not set
  since (`NoticeConditions`). So a flip by the shield, or by any other
  way, takes it away, and so does setting At launch in Settings.
- **`PageNotOpened`**: a shown page's view couldn't be built. It names
  the page (`page_name`: its title, or where it is from as its pill's
  line says, such as its host), so two of them are told apart. Its
  condition is that page's own (the Human, 2026-12-04: a notice leaves
  when its condition no longer holds): the page is still in the
  navigator and still has no view. So it stays while another lane is
  shown, and goes once the page opens, or once the page or its lane is
  closed.
- **`Refused`**: an address refused where no error page shows it (a
  dropped text that isn't an address, a folder the engine shows nothing
  for, a page's own refused navigation, a link a page can't hand on),
  the error page's own heading and reason (`Refused`, under "The error
  page"). Acknowledge-only.
- **`ShellEnded`**: a terminal's shell ended with an error
  (`viewer::Ended::notice`). Acknowledge-only.
- **`ErrorPageUnshown`**: an error page's view couldn't be built, so its
  heading and reason are said here instead. Acknowledge-only.
- **`SignInSent`**: a name and password typed in an address were sent,
  answering a site's sign-in (the passwords-in-addresses member looser;
  the Human, 2026-12-04 22:36). It is posted as they are sent, from the
  view (`ViewEvent::SignInSent`), so it says only what is true then,
  whatever the server answers: "Sent your sign-in to evil.example as
  www.bank.com", naming the site as it really is and the user name, so
  a user name dressed as a site can't pass for where the password went;
  the password is never shown. One per sending, merging as other
  events' notices do. Acknowledge-only.
- **`ShellFellBack`**: a new terminal's Shell setting isn't a program
  the account can run (`viewer::runnable_shell`: not there, not a file,
  not executable), so the terminal runs the account's shell instead.
  It names the setting's path, why, and the shell run, and where the
  setting is, in words true whether or not Show Develop menu is on
  (the Terminal group shows only while it is, D289). Acknowledge-only: it tells of the terminal that started,
  and each terminal started so tells again, merging as identical
  notices do.
- **`SettingMissing`**: an older `settings.toml` lacked At launch or a
  member of the trust switch, which its version required (`Missing`,
  under "The file's text"), or a damaged `ask` couldn't say which were
  open, so Mako took the safe value. It says Mako needs the user's
  choice for that setting, and what holds until they choose (untrusted
  at launch, or the member's safer form), and nothing of why: words
  true whatever raised the question (an older file, or a damaged
  `ask`) and at every launch it is asked at, whether the file still
  lacks the setting or already holds the safe value with the question
  open. It asks with the setting's own two choices, its labels
  the kind's (`label`): for At launch, **Keep untrusted at launch**
  (`KeepSafe`: Always untrusted) or **Use "as it was at quit"**
  (`UseDefault`: As quit); for a member, **Keep** its safer form, in the
  Settings window's words (`Member::safer_label`: Keep "Never record"), or
  **Follow the trust switch**. Main saves the answer. Its condition: the
  question still unanswered (`NoticeConditions`' `missing`), so setting
  At launch or the member in Settings takes it away too. Answering At
  launch's settles an unread At launch too (`Ui::launch_unread`), as
  setting it in Settings does, so a hand-edited file never leaves two
  At launch notices. One per question.
- **`PasswordRefused`**: an address typed with a password before its
  host was refused, the passwords-in-addresses member being at its safer
  form (the Human, 2026-12-04, b1). The error page says so in the page's
  place, as for any refused address, and this notice is the way to the
  setting: **Settings** opens the Settings window. Its condition: the
  member still at its safer form (`NoticeConditions`' `passwords_open`
  false), so a flip to trusted while it follows the switch, or setting it
  to Always open, takes it away. Text with a space that holds a password
  is refused in either form, and gives no such notice: no setting opens
  it.
- **`FileLinkAsk`**: a web page's link to a `file:` address, clicked by
  the user, waits for an answer (the Human's ruling of 2026-12-08;
  `main.md`, "Terminal messages"). It names the asking page's site (its
  origin) and the file, as `viewer::link_display` shows it (a password
  masked, bidi characters as codes), and asks **Open** (`OpenLink`) or
  **Dismiss** (`Dismiss`); it can't be acknowledged away, nor by
  Acknowledge all, so it is always answered or replaced. Its condition:
  its question is still the asking page's current one
  (`NoticeConditions`' `asks`), so a newer question from the page, its
  page stopping, or its answer takes it away. One per question.
- **`TableNotSorted`**: a table's sort was refused (W7, D256): the table
  is too large to sort in the memory available now, Mako can't tell how
  much memory it would need, or its whole read failed. Its text is the
  reader's (`table::NotHeld::message`), naming the file: "big.csv is too
  large to sort or filter in the memory available now.", or for a failed
  read "big.csv couldn't be sorted or filtered: " and the error. The grid stays
  as it was, unsorted or in the order it had. Acknowledge-only.
- **`TableNotFiltered`**: a table's filter was refused (W7, D256), for
  the same reasons and with the same texts as `TableNotSorted`. The grid
  stays as it was: its rows, its order, and the bar's text. A filter
  whose text is wrong isn't a notice; the grid's bar says it.
- **`SourceNotShown`**: Show Page Source opened nothing (D294), and its
  text says why (`SourceMissing::sentence`): the page is still loading,
  it has no source the engine can give, or its source is over the
  viewer's 4 MB. Acknowledge-only.

- **`DownloadNotAllowed`**: macOS refused Mako the folder a download
  was to go to (`DownloadFailure::NotAllowed`, B134), so the download
  failed before it started. It names the folder, says where the user
  allows Mako, and gives the one click there: **Open System Settings**
  (`PrivacySettings`) opens Privacy & Security's Files and Folders
  (`wrapper/macos.md`), or **Dismiss** (`Dismiss`, the same answer a
  link's question has) lets it go. A notice
  with an answer can't be acknowledged, and this one has no condition to
  take it away (whether macOS now allows Mako is known only by looking
  in the folder again), so Dismiss is its way out. It is an event's: the
  next download looks again, and goes ahead once allowed; refusals merge
  as identical notices do. Only macOS makes it.
- **`DownloadUnanswered`**: a download ended while macOS was still
  asking the user whether Mako may use its folder
  (`DownloadFailure::Unanswered`): WebKit gives up on a request whose
  file isn't decided (a Mac run of 2026-12-24 saw it time out, -1001,
  after about a minute). It names the folder and has the same two
  answers as `DownloadNotAllowed`, for the same reasons. Open System
  Settings is offered here too because the question it was waiting on
  may be out of sight (behind a window, or on another space) or already
  gone, and System Settings is the one place sure to hold the answer;
  without it the user would know only that the download failed. Only
  macOS makes it.
- **`FileNotOpened`**: a file picked by Open File… wasn't opened,
  because the page it was chosen over changed while the picker was up
  (`answer_goes`). It names the file, shown inertly as a local file's
  pill is (`untitled_title`), and says to choose Open File again. It is
  an event's. In practice only the Mac makes it: its open panel is a
  sheet, and the menu bar still acts while it is up.

A kind with a condition tells of a state, so one of it is open at a
time: adding another while one is open adds nothing (`Notices::add`).
For `PageNotOpened` the state is one page's, so it is one per page
(`same_state`).

A kind without a condition tells of an event, which can come again.
Identical notices merge into one with a count (the Human, 2026-12-04):
one the same as a notice still open (the same kind and the same text:
equal `NoticeKind`s, each of which holds only what its title and its
text are made from) adds nothing new, but counts that one up (`count`,
shown as "×12" on its line), moves it to the newest place and gives it
the new time. Acknowledging it removes it whatever its count. A
refusal's kind holds its reason, not the address refused: its title and
text are the reason's fixed heading and sentence (`Refused`), so
refusals for the same reason merge whatever addresses they were for.
So a page that is refused again and again, a redirect loop to a refused
address, makes one notice, not a list it fills.

The pane's own notice (a damaged file read at launch, a save that
failed) stays in the Sidebar, where it was: it is the Sidebar's state,
replaced and cleared by what is done there.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum NoticeKind {
    TrustAtLaunch,
    PageNotOpened { page: String, name: String },
    Refused(Refused),
    ShellEnded(String),
    ErrorPageUnshown { heading: &'static str, reason: String },
    PasswordRefused,
    SignInSent { site: String, name: String },
    ShellFellBack { shell: String, why: String, fallback: String },
    SettingMissing(Missing),
    FileLinkAsk { page: String, seq: u64, site: String, shown: String },
    TableNotSorted(String),
    TableNotFiltered(String),
    SourceNotShown(SourceMissing),
    DownloadNotAllowed(String),
    DownloadUnanswered(String),
    FileNotOpened(String),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum NoticeAction {
    TrustNow,
    Settings,
    KeepSafe,
    UseDefault,
    OpenLink,
    Dismiss,
    PrivacySettings,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SourceMissing {
    Loading,
    None,
    TooLarge,
}

impl SourceMissing {
    pub fn sentence(self) -> &'static str {
        match self {
            SourceMissing::Loading => "The page is still loading. Its source can be shown once it has loaded.",
            SourceMissing::None => "The engine has no source for this page.",
            SourceMissing::TooLarge => "This page's source is too large to show: it is over 4 MB.",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Missing {
    TrustAtLaunch,
    Member(Member),
}

impl Missing {
    pub fn key(self) -> String {
        match self {
            Missing::TrustAtLaunch => "trust-at-launch".to_string(),
            Missing::Member(m) => format!("trust.{}", m.key()),
        }
    }

    pub fn from_key(key: &str) -> Option<Missing> {
        match key {
            "trust-at-launch" => Some(Missing::TrustAtLaunch),
            _ => MEMBERS.into_iter().find(|m| key.strip_prefix("trust.") == Some(m.key())).map(Missing::Member),
        }
    }
}
```

What a kind's condition is read from (`NoticeConditions`), which main
gives as things stand whenever the bar is sent its state: whether the
switch is trusted, whether At launch is still unread (it was at launch,
and the user hasn't set it since, `Ui::launch_unread`), whether a
page has no view: the ids of the navigator's pages, in any lane, with
neither a view nor an error page in their place, and whether a typed
address's password opens now (`passwords_open`: the passwords-in-addresses
member's looser form), which older file's questions are still
unanswered (`missing`, the settings' `ask`), and the link questions still
waiting, by the terminal or page that asked and their numbers (`asks`).

```rust
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct NoticeConditions {
    pub trusted: bool,
    pub launch_unread: bool,
    pub unopened: Vec<String>,
    pub passwords_open: bool,
    pub missing: Vec<Missing>,
    pub asks: Vec<(String, u64)>,
}

impl NoticeKind {
    pub fn title(&self) -> &'static str {
        match self {
            NoticeKind::TrustAtLaunch => "Started untrusted",
            NoticeKind::PageNotOpened { .. } => "A page couldn't be opened",
            NoticeKind::Refused(why) => why.heading(),
            NoticeKind::ShellEnded(_) => "A shell ended with an error",
            NoticeKind::ErrorPageUnshown { heading, .. } => heading,
            NoticeKind::PasswordRefused => "A password in an address was refused",
            NoticeKind::SignInSent { .. } => "Sent a sign-in typed in an address",
            NoticeKind::ShellFellBack { .. } => "The Shell setting couldn't be run",
            NoticeKind::SettingMissing(_) => "A setting was missing",
            NoticeKind::FileLinkAsk { .. } => "A page links to a file on this computer",
            NoticeKind::TableNotSorted(_) => "A table couldn't be sorted",
            NoticeKind::TableNotFiltered(_) => "A table couldn't be filtered",
            NoticeKind::SourceNotShown(_) => "A page's source couldn't be shown",
            NoticeKind::DownloadNotAllowed(_) => "A download wasn't allowed",
            NoticeKind::DownloadUnanswered(_) => "A download ended while macOS asked",
            NoticeKind::FileNotOpened(_) => "A file wasn't opened",
        }
    }

    pub fn detail(&self) -> String {
        match self {
            NoticeKind::TrustAtLaunch => "Your trust-at-launch setting couldn't be read, so Mako started untrusted.".to_string(),
            NoticeKind::PageNotOpened { name, .. } => format!("{name} couldn't be opened. Select its lane to try again."),
            NoticeKind::Refused(why) => why.reason().to_string(),
            NoticeKind::ShellEnded(text) => text.clone(),
            NoticeKind::ErrorPageUnshown { reason, .. } => reason.clone(),
            NoticeKind::PasswordRefused => "An address typed with a password before its host isn't opened. Passwords in addresses, in Settings, chooses when it is.".to_string(),
            NoticeKind::SignInSent { site, name } => format!("Sent your sign-in to {site} as {name}"),
            NoticeKind::ShellFellBack { shell, why, fallback } => format!(
                "{shell:?} {why}, so the new terminal runs your account's shell, {fallback}. Shell is in Settings, General, under Terminal, which shows while Show Develop menu is on."
            ),
            NoticeKind::SettingMissing(Missing::TrustAtLaunch) => {
                "Mako needs your choice for At launch. Until you choose, Mako starts untrusted.".to_string()
            }
            NoticeKind::SettingMissing(Missing::Member(m)) => format!(
                "Mako needs your choice for {} in Trust. Until you choose, it is \u{201c}{}\u{201d}.",
                m.name(),
                m.safer_label()
            ),
            NoticeKind::FileLinkAsk { site, shown, .. } => format!("{site} links to {shown}. Open it?"),
            NoticeKind::TableNotSorted(text) | NoticeKind::TableNotFiltered(text) => text.clone(),
            NoticeKind::SourceNotShown(why) => why.sentence().to_string(),
            NoticeKind::DownloadNotAllowed(folder) => format!(
                "Mako isn't allowed to save to {folder}. Allow Mako in System Settings, Privacy & Security, Files and Folders, then download again."
            ),
            NoticeKind::DownloadUnanswered(folder) => format!(
                "The download ended while macOS was asking whether Mako may save to {folder}. Answer macOS's question, or allow Mako in System Settings, Privacy & Security, Files and Folders, then download again."
            ),
            NoticeKind::FileNotOpened(name) => format!(
                "{name} wasn't opened: the page Open File was chosen over changed while the file was being chosen. Choose Open File again."
            ),
        }
    }

    pub fn actions(&self) -> &'static [NoticeAction] {
        match self {
            NoticeKind::TrustAtLaunch => &[NoticeAction::TrustNow, NoticeAction::Settings],
            NoticeKind::PasswordRefused => &[NoticeAction::Settings],
            NoticeKind::SettingMissing(_) => &[NoticeAction::KeepSafe, NoticeAction::UseDefault],
            NoticeKind::FileLinkAsk { .. } => &[NoticeAction::OpenLink, NoticeAction::Dismiss],
            NoticeKind::DownloadNotAllowed(_) | NoticeKind::DownloadUnanswered(_) => {
                &[NoticeAction::PrivacySettings, NoticeAction::Dismiss]
            }
            _ => &[],
        }
    }

    pub fn label(&self, action: NoticeAction) -> String {
        let member = match self {
            NoticeKind::SettingMissing(Missing::Member(m)) => Some(*m),
            _ => None,
        };
        match (action, member) {
            (NoticeAction::TrustNow, _) => "Trust now".to_string(),
            (NoticeAction::Settings, _) => "Settings".to_string(),
            (NoticeAction::OpenLink, _) => "Open".to_string(),
            (NoticeAction::Dismiss, _) => "Dismiss".to_string(),
            (NoticeAction::PrivacySettings, _) => "Open System Settings".to_string(),
            (NoticeAction::KeepSafe, Some(m)) => format!("Keep \u{201c}{}\u{201d}", m.safer_label()),
            (NoticeAction::KeepSafe, None) => "Keep untrusted at launch".to_string(),
            (NoticeAction::UseDefault, Some(_)) => "Follow the trust switch".to_string(),
            (NoticeAction::UseDefault, None) => "Use \u{201c}as it was at quit\u{201d}".to_string(),
        }
    }

    pub fn acknowledge_only(&self) -> bool {
        self.actions().is_empty()
    }

    pub fn settings_tab(&self) -> SettingsTab {
        match self {
            // Each kind chooses, so a new one must: At launch and
            // Passwords in addresses are Trust's; the kinds with no
            // Settings answer never open the window, and name General.
            NoticeKind::TrustAtLaunch | NoticeKind::PasswordRefused | NoticeKind::SettingMissing(_) => SettingsTab::Trust,
            NoticeKind::PageNotOpened { .. }
            | NoticeKind::Refused(_)
            | NoticeKind::ShellEnded(_)
            | NoticeKind::ErrorPageUnshown { .. }
            | NoticeKind::SignInSent { .. }
            | NoticeKind::ShellFellBack { .. }
            | NoticeKind::FileLinkAsk { .. }
            | NoticeKind::TableNotSorted(_)
            | NoticeKind::TableNotFiltered(_)
            | NoticeKind::SourceNotShown(_)
            | NoticeKind::DownloadNotAllowed(_)
            | NoticeKind::DownloadUnanswered(_)
            | NoticeKind::FileNotOpened(_) => SettingsTab::General,
        }
    }

    pub fn has_condition(&self) -> bool {
        matches!(
            self,
            NoticeKind::TrustAtLaunch
                | NoticeKind::PageNotOpened { .. }
                | NoticeKind::PasswordRefused
                | NoticeKind::SettingMissing(_)
                | NoticeKind::FileLinkAsk { .. }
        )
    }

    pub fn same_state(&self, other: &NoticeKind) -> bool {
        match (self, other) {
            (NoticeKind::PageNotOpened { page: a, .. }, NoticeKind::PageNotOpened { page: b, .. }) => a == b,
            _ => self == other,
        }
    }

    pub fn relevant(&self, now: &NoticeConditions) -> bool {
        match self {
            NoticeKind::TrustAtLaunch => !now.trusted && now.launch_unread,
            NoticeKind::PageNotOpened { page, .. } => now.unopened.contains(page),
            NoticeKind::PasswordRefused => !now.passwords_open,
            NoticeKind::SettingMissing(m) => now.missing.contains(m),
            NoticeKind::FileLinkAsk { page, seq, .. } => now.asks.iter().any(|(p, s)| p == page && s == seq),
            _ => true,
        }
    }

    pub fn name(&self) -> &'static str {
        match self {
            NoticeKind::TrustAtLaunch => "trust-at-launch",
            NoticeKind::PageNotOpened { .. } => "page-not-opened",
            NoticeKind::Refused(_) => "refused",
            NoticeKind::ShellEnded(_) => "shell-ended",
            NoticeKind::ErrorPageUnshown { .. } => "error-page-unshown",
            NoticeKind::PasswordRefused => "password-refused",
            NoticeKind::SignInSent { .. } => "sign-in-sent",
            NoticeKind::ShellFellBack { .. } => "shell-fell-back",
            NoticeKind::SettingMissing(_) => "setting-missing",
            NoticeKind::FileLinkAsk { .. } => "file-link-ask",
            NoticeKind::TableNotSorted(_) => "table-not-sorted",
            NoticeKind::TableNotFiltered(_) => "table-not-filtered",
            NoticeKind::SourceNotShown(_) => "source-not-shown",
            NoticeKind::DownloadNotAllowed(_) => "download-not-allowed",
            NoticeKind::DownloadUnanswered(_) => "download-unanswered",
            NoticeKind::FileNotOpened(_) => "file-not-opened",
        }
    }
}
```

`Notices` holds the notices still open, oldest first, each with its id,
the time of day it last came (`when`, as `clock_time` writes it) and how
many times it came (`count`, 1 for a notice that came once), and the
order the pane shows them in: newest first, the default, or oldest first
(the Human, 2026-12-04; there is no reordering by hand). The order is
the order of coming, a merged notice's last coming its own, kept in the
list itself, so two notices in the same millisecond still sort. Ids
count up from 1 and are never reused in a run, so an old id never names
a new notice; a merged notice keeps its id, so the pane's keyboard and
expanded line stay on it, and a message for it still names it.

`add` gives the id of the notice that holds what was added: a new one,
or the open one it merged into; none when a state's notice is open
already. `get` is a notice still open, by id.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Notice {
    pub id: u64,
    pub kind: NoticeKind,
    pub when: String,
    pub count: u32,
}

#[derive(Debug, Default)]
pub struct Notices {
    open: Vec<Notice>,
    last_id: u64,
    oldest_first: bool,
}

impl Notices {
    pub fn add(&mut self, kind: NoticeKind, when: String) -> Option<u64> {
        if kind.has_condition() && self.open.iter().any(|n| n.kind.same_state(&kind)) {
            return None;
        }
        if let Some(at) = self.open.iter().position(|n| n.kind == kind) {
            let mut same = self.open.remove(at);
            same.count = same.count.saturating_add(1);
            same.when = when;
            let id = same.id;
            self.open.push(same);
            return Some(id);
        }
        self.last_id += 1;
        self.open.push(Notice { id: self.last_id, kind, when, count: 1 });
        Some(self.last_id)
    }

    pub fn get(&self, id: u64) -> Option<&Notice> {
        self.open.iter().find(|n| n.id == id)
    }

    pub fn count(&self) -> usize {
        self.open.len()
    }

    pub fn acknowledgeable(&self) -> usize {
        self.open.iter().filter(|n| n.kind.acknowledge_only()).count()
    }

    pub fn act(&mut self, id: u64, action: NoticeAction) -> Option<NoticeAction> {
        let at = self.open.iter().position(|n| n.id == id && n.kind.actions().contains(&action))?;
        self.open.remove(at);
        Some(action)
    }

    pub fn acknowledge(&mut self, id: u64) -> bool {
        let Some(at) = self.open.iter().position(|n| n.id == id && n.kind.acknowledge_only()) else { return false };
        self.open.remove(at);
        true
    }

    pub fn acknowledge_all(&mut self) -> usize {
        let before = self.open.len();
        self.open.retain(|n| !n.kind.acknowledge_only());
        before - self.open.len()
    }

    pub fn prune(&mut self, now: &NoticeConditions) -> Vec<u64> {
        let gone = self.open.iter().filter(|n| !n.kind.relevant(now)).map(|n| n.id).collect();
        self.open.retain(|n| n.kind.relevant(now));
        gone
    }

    pub fn set_newest_first(&mut self, newest: bool) -> bool {
        let changed = self.oldest_first == newest;
        self.oldest_first = !newest;
        changed
    }

    pub fn newest_first(&self) -> bool {
        !self.oldest_first
    }

    pub fn sorted(&self) -> Vec<&Notice> {
        let mut all: Vec<&Notice> = self.open.iter().collect();
        if !self.oldest_first {
            all.reverse();
        }
        all
    }

    pub fn latest(&self) -> Option<&Notice> {
        self.open.last()
    }
}
```

A notice's time is written as the History tab writes a visit's
(`clock_time`, under "The pane's History and Favorites tabs"): hours and
minutes on the 24-hour clock, local. The pane's page can't write it
itself: our pages read no clock (`tests/no_timers.rs`).

The right pane is sent the notices in the order chosen, each its id, its
title, its details, its time, its count, whether it is acknowledge-only
(a ✓ on its line) and its buttons (each its action's name and label,
shown once its line is expanded); the order (`newest`), and how many are
acknowledge-only, so the pane greys out Acknowledge All while none is
open. The bar is sent the bell's state (`BellState`): the count of
notices open (a merged one counts once), whether the right pane is open,
the newest notice's id and words, which the bar's live region reads out
when a newer one comes: one with a higher id than any read before, so a
notice merged again is not read out again; and the downloads' progress
(`progress`, `DownloadList::progress`, which the `Ui` puts in; `bell`
leaves it `None`).

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct NoticeButtonState {
    pub action: NoticeAction,
    pub label: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct NoticeItemState {
    pub id: u64,
    pub title: &'static str,
    pub detail: String,
    pub when: String,
    pub count: u32,
    pub acknowledge: bool,
    pub buttons: Vec<NoticeButtonState>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct NoticesState {
    pub items: Vec<NoticeItemState>,
    pub newest: bool,
    pub acknowledgeable: usize,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct LatestNotice {
    pub id: u64,
    pub text: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct BellState {
    pub count: usize,
    pub open: bool,
    pub latest: Option<LatestNotice>,
    pub progress: Option<u32>,
}

impl Notices {
    pub fn state(&self) -> NoticesState {
        let item = |n: &Notice| NoticeItemState {
            id: n.id,
            title: n.kind.title(),
            detail: n.kind.detail(),
            when: n.when.clone(),
            count: n.count,
            acknowledge: n.kind.acknowledge_only(),
            buttons: n.kind.actions().iter().map(|&action| NoticeButtonState { action, label: n.kind.label(action) }).collect(),
        };
        NoticesState { items: self.sorted().into_iter().map(item).collect(), newest: self.newest_first(), acknowledgeable: self.acknowledgeable() }
    }

    pub fn bell(&self, open: bool) -> BellState {
        let latest = self.latest().map(|n| LatestNotice { id: n.id, text: format!("{}. {}", n.kind.title(), n.kind.detail()) });
        BellState { count: self.count(), open, latest, progress: None }
    }
}
```

### The right pane

The notices and the downloads list share one pane (the Human,
2026-12-05): a trusted view floating over the right edge of the page
area (`notices_panel`), with two tabs, **Notices** and **Downloads**, in
the Sidebar's tab style and keys (`assets/chrome/pane.html`), and one
button at the bar's right end, the bell, in place of the bell and the
Downloads button the two had before. Which tab it shows is a
`RightTab`, sent to its page and back as `notices` or `downloads`.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum RightTab {
    Notices,
    Downloads,
}

impl RightTab {
    pub fn name(self) -> &'static str {
        match self {
            RightTab::Notices => "notices",
            RightTab::Downloads => "downloads",
        }
    }
}
```

What opens it says at which tab. Whatever told of a notice opens it at
Notices (a notice at launch); Show Downloads (its key, the menus) opens
it at Downloads. A download starting opens nothing: the bell's progress
shows it (the Human, 2026-12-05). The bell opens it at the tab
most relevant (`right_button_tab`): Notices while any notice is open,
which its badge counts, since a notice waits for the user and a
download doesn't; otherwise the tab shown last, which the user chose
there or something opened it at. The last tab is kept in memory only
(`Ui::right_tab`): Notices at every launch, and nothing of it saved.

```rust
pub fn right_button_tab(notices_open: usize, last: RightTab) -> RightTab {
    if notices_open > 0 {
        RightTab::Notices
    } else {
        last
    }
}
```

The pane is sent the navigator's rows, each as the pane displays it, a
notice, the number of the last numbered pane message handled
(`handled`, 0 for none since the pane's page last said it was ready; see
`parse_pane_numbered`), and `ended`, set in the first state sent after
main ended a press or a drag on its own (`Ui::end_drag_here`, S4), so the
pane ends it too, sending nothing; the tab it shows (`tab`, M6 T36), and
the list of that tab, if it is History or Favorites (`history`,
`favorites`, under "The pane's History and Favorites tabs"), and none
for the other two, so a state carries at most one list. The field names
here are single words, so they need no renaming.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneState {
    pub rows: Vec<PaneRow>,
    pub sections: Vec<PaneSection>,
    pub notice: String,
    pub handled: u64,
    pub ended: bool,
    pub tab: Tab,
    pub history: Option<PaneHistory>,
    pub favorites: Option<PaneFavorites>,
}
```

A row has its id, the id of the section it is in (empty for a loose row),
whether it is selected, and its pages, in order, one to three (D177): the
pane draws a pill for each, the first on the left. `can_favorite_lane`
is whether Add Lane to Favorites would apply to this lane (the menu
bar's rule, for this row), and `lane_starred` whether it is a favorite
now, so the lane's menu greys and names its item as the menu bar's does.
`can_add_favorite` is whether a drop of this row on the Favorites tab
would add one: a lane of two or three that is not a favorite yet, or a
lane of one whose page the star could add and that is not a favorite yet.
The rows are every row,
in the list's order (`Navigator::rows`), a collapsed section's too, which
the pane doesn't draw but for the selected one, drawn under its header.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneRow {
    pub id: String,
    pub section: String,
    pub selected: bool,
    pub pages: Vec<PanePage>,
    pub can_favorite_lane: bool,
    pub lane_starred: bool,
    pub can_add_favorite: bool,
}
```

A section has its id, its name, whether it is collapsed, and `at`, the
index in `rows` where it starts: its first row's, or for an empty section
that of the first row after it (the number of rows, at the end). The
sections are in the list's order, so the pane puts the list back
together from the two: a section's header goes before the row at its
`at`, after any section before it with the same `at` (an empty one), and
its rows are the ones with its id.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneSection {
    pub id: String,
    pub name: String,
    pub collapsed: bool,
    pub at: usize,
}
```

A page has its id, its title, a `detail` line (the page's host, "Local
file" for a `file:` page, "Empty" for any other page with no host,
"Launcher" for a launcher, or "Terminal" for a terminal; running or
not), its `kind`
(`page`, `terminal` or `launcher`, the page's own, which the pane uses
where the detail line would be the wrong test: a host is not a kind),
whether it is
running, which the pane shows as a dot, whether it is the active
viewer (`active`, D176: the selected row's focused page), whose pill the
pane marks in a row of two or three. A pill has no page icon (D170,
reopened: the Human chose none, 2026-12-19): Mako fetches none, and the
pane's state names none. A page shown under an error page is sent the
error page's pill instead (`error_pill`, under "A load that failed"),
still its own kind.
`can_add_favorite` is whether a drop of this page on the Favorites tab
would add it: a page the star could add (`favorite_of`) that is not a
one-page favorite yet. The Favorites tab's highlight reads these flags
and lights only for a drop Rust will accept.
`tooltip` is what the pill shows on hover: a web page's full address
while it is not running (D218; the Human, 2026-12-04), so an unloaded
lane says where it will go; empty otherwise, for no tooltip.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PanePage {
    pub id: String,
    pub title: String,
    pub detail: String,
    pub kind: Kind,
    pub running: bool,
    pub active: bool,
    pub can_add_favorite: bool,
    pub tooltip: String,
}
```

A refused navigation's reason (`viewer::Reason`) becomes a sentence for
the user: on the error page, when the user asked for the address (below),
and otherwise in a notice (`NoticeKind::Refused`, under "The notices").

```rust
impl crate::viewer::Reason {
    pub fn notice(self) -> &'static str {
        use crate::viewer::Reason;
        match self {
            Reason::Unparseable => "Not a valid address",
            Reason::Credentials => "Refused: address contains a username or password",
            Reason::Script => "Refused: a typed address can't run a script",
            Reason::NewDocument => "Refused: a new document is opened only from New Document",
            Reason::PageSource => "Refused: a page's source is opened only from Show Page Source",
            Reason::PlainHttp => "Refused: plain HTTP is only allowed on your local network",
        }
    }
}
```

### The error page

An address the user asked for and the browser refused (D141) is shown the
way other browsers show one: our own error page in the view, in the page's
place, while the address field keeps the address (`main.md`, "Refused
addresses"). Nothing on it comes from a page. Three things are refused
this way, each with its own heading (`Refused`), and the rest are refused
in a notice instead ("The notices"):

- `NotAnAddress`: blank text, text that is an address but not one
  `normalize_input` accepts, or a URL longer than `MAX_URL`. A search the
  address field types is loaded instead (D215, `user_address`);
- `Policy`: an address the request policy refuses as typed (D20), with
  the policy's reason;
- `FromPage`: a `file:`, `data:` or `blob:` link dragged from one of our
  web pages onto the launcher or the bar (D147);
- `Folder`: a folder (or a macOS package, an app or a bundle, which is
  a folder on disk) dropped on the launcher or the bar, or typed as a
  `file:` address, where the engine shows no folder (macOS;
  `refuses_folder`, below; M5 Q26, the Agent's default, provisional).
  Every route gives it to a notice, with its sentence (`main.md`,
  `navigate_user` and `dropped`), never to the error page; its heading
  is its sentence, only so the match is whole.
- `MarkdownLink`: a Markdown page's link to anything but a Markdown or
  table file, wherever it is, or a web page (W4, W6, `wrapper/mod.md`,
  "The Markdown viewer"), said in a notice;
- `PageMarkdownLink`: a local web page's link to a Markdown file that
  doesn't open (W4), said in a notice;
- `PageTableLink`: the same for a link to a table file (W6).
- `PageFileLink`: a local web page's link the user clicked or opened
  behind to a file that is neither Markdown nor a table, which on macOS
  opens only from the page's folder or below (the Human's ruling of
  2026-12-05 06:22, (a): only a viewer's file opens from anywhere;
  `macos.md`, "A local page's links out of its folder"; `wrapper/mod.md`,
  `judge`), said in a notice: one out of the folder (`OutsideFolder`),
  a folder rather than a file (`OtherKind`), and a lane made from such a
  link whose file's name has led to another file since (`Moved`).
  WebKitGTK follows such a link itself, so Linux gives it only where a
  test hook asks for macOS's rule (`wrapper::behind_in_folder`).

Each of the four carries why (`LinkWhy`), so the notice says it: a
link that asks for a new window (a viewer's file opens in the page's
place only), a file that isn't there or can't be read, one whose name
leads to a file of another kind, a lane whose file's name has led to
another file since its link was judged, and a link judged while the
page's reader couldn't be started (`Busy`). A refusal of no such cause (another scheme, an
address with a query, a page that isn't local) says only what opens from
there. `link_why` reads the cause from the viewer's own refusal
(`viewer::markdown::Refusal`).

The other sentences are the ones the bar's notice gave before
(`Reason::notice` for the policy's), so what the user reads is
unchanged; the heading is new. A load the engine refused or that failed is shown on the same page
(`Failure`, below; O7, D174).

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Refused {
    NotAnAddress,
    Policy(crate::viewer::Reason),
    FromPage,
    Folder,
    MarkdownLink(LinkWhy),
    PageMarkdownLink(LinkWhy),
    PageTableLink(LinkWhy),
    PageFileLink(LinkWhy),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LinkWhy {
    NewWindow,
    Missing,
    OtherKind,
    Moved,
    OutsideFolder,
    Busy,
    Other,
}

pub fn link_why(why: crate::viewer::markdown::Refusal) -> LinkWhy {
    use crate::viewer::markdown::Refusal as R;
    match why {
        R::NotFound | R::Unreadable => LinkWhy::Missing,
        R::NotMarkdown | R::NotImage => LinkWhy::OtherKind,
        R::Moved => LinkWhy::Moved,
        R::Outside => LinkWhy::OutsideFolder,
        R::Busy => LinkWhy::Busy,
        R::NotOurs | R::Query | R::Scheme | R::Frame | R::TooLarge | R::Budget | R::Unasked => LinkWhy::Other,
    }
}

impl Refused {
    pub fn heading(self) -> &'static str {
        match self {
            Refused::NotAnAddress => "This isn't an address",
            Refused::Policy(_) => "This address was refused",
            Refused::FromPage
            | Refused::MarkdownLink(_)
            | Refused::PageMarkdownLink(_)
            | Refused::PageTableLink(_)
            | Refused::PageFileLink(_) => {
                "This link was refused"
            }
            Refused::Folder => "This can't be opened here",
        }
    }

    pub fn reason(self) -> &'static str {
        match self {
            Refused::NotAnAddress => "Not an address. Type a web address, such as example.com",
            Refused::Policy(reason) => reason.notice(),
            Refused::FromPage => "Refused: a page's link can't open a file, data or blob address here",
            Refused::Folder => "This can't be opened here",
            Refused::PageFileLink(LinkWhy::OutsideFolder) => "Only Markdown and table files open from outside this page's folder",
            Refused::MarkdownLink(LinkWhy::NewWindow | LinkWhy::OtherKind | LinkWhy::Other) => {
                "Only Markdown files, table files and web pages open from here"
            }
            Refused::MarkdownLink(why) | Refused::PageMarkdownLink(why) | Refused::PageTableLink(why) | Refused::PageFileLink(why) => match why {
                LinkWhy::NewWindow => "This file can't open in a new window",
                LinkWhy::Missing => "This file isn't there, or can't be read",
                LinkWhy::OtherKind => "This file's name leads to a file of another kind",
                LinkWhy::Moved => "This file's name now leads to another file",
                LinkWhy::Busy => "This file can't be read just now",
                LinkWhy::OutsideFolder | LinkWhy::Other => "This file can't be opened from here",
            },
        }
    }
}
```

What the error page is given: the heading, the address as the user gave
it (`address`, below), and the reason. It is handed to the page as JSON
data and set as text (`assets/error/error.html`), never as markup, so an
address holding `<` shows as typed. The reason is owned text, since a
failed load of no kind of ours says what the engine said (`load_refusal`,
below).

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Refusal {
    pub heading: &'static str,
    pub address: String,
    pub reason: String,
}
```

`refusal` makes it from what the user typed or dropped. For an address the
policy refused, or a page's link, the address is the URL the text
normalized to, so it reads as the browser would have loaded it (a refused
`example.com` typed with `http://` reads `http://example.com/`). Text that
isn't an address is kept as the user typed it, trimmed, as every browser
keeps typed text in its field: even when it made a URL, that URL was too
long to be one. (Only typed text gets here: text dropped that isn't an
address is a notice instead, `main.md`, so a page's
text that isn't an address never reaches the field or our page; M5 T9
round 2, Q40's provisional default. A page's link that is an address,
refused, is shown as the refused address, as the URL parser wrote it.) Either way it is then made safe to show
(`shown_safely`, below). The text reached the browser in a bar message or
a drop, both bounded, so it needs no bound of its own here.

```rust
pub fn refusal(input: &str, why: Refused) -> Refusal {
    let given = || input.trim().to_string();
    let address = match why {
        Refused::NotAnAddress => given(),
        Refused::Policy(_)
        | Refused::FromPage
        | Refused::Folder
        | Refused::MarkdownLink(_)
        | Refused::PageMarkdownLink(_)
        | Refused::PageTableLink(_)
        | Refused::PageFileLink(_) => {
            normalize_input(input).unwrap_or_else(given)
        }
    };
    Refusal { heading: why.heading(), address: shown_safely(&address), reason: why.reason().into() }
}
```

### A load that failed

A page's load the engine refused, or that failed, before the page
committed, is shown on the same error page (O7, D174), in that page's
place, with the address that failed kept in the field (`main.md`,
"Refused addresses"). The kind of failure is the engine's: it is read
from the error WebKit reports, its domain and code, and nothing is
guessed from the address or the page (`failure`). Four kinds have a
sentence of their own (`Failure`):

- `Blocked`: the block lists block the page itself (a `$document`
  filter, D156). WebKit reports a page its content rules block as
  "blocked by a content blocker", code 104 of its policy errors, on both
  systems (`WebKitPolicyError` on Linux, `WebKitErrorDomain` on macOS).
  The local-network guard's rules never block a page itself, only what a
  page loads (`viewer.md`, `block`), so on a page this is always the
  block lists.
- `BadCertificate`: the site's certificate isn't one the system trusts
  for it (expired, not yet valid, for another name, or from an unknown
  authority): on Linux GLib's `G_TLS_ERROR_BAD_CERTIFICATE`
  (`g-tls-error-quark` 2), which WebKitGTK reports once its own
  `load-failed-with-tls-errors` goes unanswered; on macOS
  `NSURLErrorDomain`'s certificate errors, -1201 to -1204 (bad date,
  untrusted, unknown root, not yet valid), and its generic TLS failure,
  `NSURLErrorSecureConnectionFailed` (-1200), when the error carries the
  server's trust that failed (`peer_trust`: the URL loading system's
  `NSURLErrorFailingURLPeerTrustErrorKey`, which `wrapper/macos.md`
  reads). WebKit's network process judges the certificate itself and
  refuses it, and the load then fails with -1200, not a certificate
  code: a self-signed and an expired certificate both did (F10, M5's Mac
  session of 2026-11-22). A -1200 without the peer's trust failed before
  any certificate was judged, and is `Other`. The client certificate's
  codes, -1205 and -1206 (the server rejected or asked for the user's
  certificate), aren't about the site's, and are `Other` too.
- `CantConnect`: no connection to the server: on Linux GIO's
  `G_IO_ERROR_CONNECTION_REFUSED` (`g-io-error-quark` 39); on macOS
  `NSURLErrorCannotConnectToHost` (-1004).
- `HostNotFound`: the site's name couldn't be looked up: on Linux GIO's
  resolver errors `NOT_FOUND` (0) and `TEMPORARY_FAILURE` (1, no name
  server answered); on macOS `NSURLErrorCannotFindHost` (-1003) and
  `NSURLErrorDNSLookupFailed` (-1006).

Any other error is `Other`, and its page says what the engine said (the
error's own message). The failures the engine shows no page for, by its
own rule, show none here either (`failure` is `None`): a cancelled load
(the user's Stop, or a newer navigation; `WebKitNetworkError` 302 on
Linux, `NSURLErrorCancelled` -999 on macOS), a load a policy decision
ended (a navigation that became a download, or one the request policy
refused, which a notice tells; 102 of WebKit's policy
errors), and a load a plug-in takes over (204 of WebKit's plug-in
errors). Those three are the ones WebKitGTK's own default handler for a
failed load leaves without its error page (`webkitWebViewLoadFail`).

The Linux codes are the ones WebKitGTK 2.52.6 reported in O7's probe (a
`$document` filter, a certificate for other names, a closed port, an
unknown host), and the integration suite checks them (`load-failures`);
the macOS codes are Apple's documented constants and WebKit's own
(`WebKitErrorFrameLoadBlockedByContentBlocker` is 104). On a Mac (M5's
session of 2026-11-22) -1003 and -1004 were seen, and a bad certificate
came as -1200, with the peer's trust (seen 2026-11-23, F10). The
domains of the two engines differ, so one table holds both.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Failure {
    Blocked,
    BadCertificate,
    CantConnect,
    HostNotFound,
    Other,
}

pub fn failure(domain: &str, code: i64, peer_trust: bool) -> Option<Failure> {
    let kind = match (domain, code) {
        ("WebKitNetworkError", 302) | ("NSURLErrorDomain", -999) => return None,
        ("WebKitPolicyError" | "WebKitErrorDomain", 102) => return None,
        ("WebKitPluginError" | "WebKitErrorDomain", 204) => return None,
        ("WebKitPolicyError" | "WebKitErrorDomain", 104) => Failure::Blocked,
        ("g-tls-error-quark", 2) | ("NSURLErrorDomain", -1204..=-1201) => Failure::BadCertificate,
        ("NSURLErrorDomain", -1200) if peer_trust => Failure::BadCertificate,
        ("g-io-error-quark", 39) | ("NSURLErrorDomain", -1004) => Failure::CantConnect,
        ("g-resolver-error-quark", 0 | 1) | ("NSURLErrorDomain", -1003 | -1006) => Failure::HostNotFound,
        _ => Failure::Other,
    };
    Some(kind)
}
```

Each kind's heading and sentence. The headings are the ones other
browsers give the same failures (Safari's and Chrome's "This connection
is not private" and "This site can't be reached"); a bad certificate's
sentence says "Refused", as a refused address's does, since the browser
chose not to load it. `Other` has no sentence of its own: the engine's
message is its reason.

```rust
impl Failure {
    pub fn heading(self) -> &'static str {
        match self {
            Failure::Blocked => "This page was blocked",
            Failure::BadCertificate => "This connection isn't private",
            Failure::CantConnect | Failure::HostNotFound => "This site can't be reached",
            Failure::Other => "This page couldn't be loaded",
        }
    }

    pub fn reason(self) -> Option<&'static str> {
        match self {
            Failure::Blocked => Some("Blocked: the block lists block this page"),
            Failure::BadCertificate => Some("Refused: the site's certificate isn't valid"),
            Failure::CantConnect => Some("Couldn't connect to the server"),
            Failure::HostNotFound => Some("The site's server couldn't be found"),
            Failure::Other => None,
        }
    }
}
```

`load_refusal` makes the error page's data for a failed load: the kind's
heading, the address that failed (`url`, as the engine gives it), and the
kind's sentence, or for `Other` the engine's `message`, or, if the engine
said nothing, that the page couldn't be loaded. The address and the
message are made safe to show (`shown_safely`, below), as a refused
address is: the engine's message can hold the address's host.

```rust
pub fn load_refusal(url: &str, kind: Failure, message: &str) -> Refusal {
    let reason = match kind.reason() {
        Some(reason) => reason.to_string(),
        None if message.trim().is_empty() => "The page couldn't be loaded".to_string(),
        None => shown_safely(message),
    };
    Refusal { heading: kind.heading(), address: shown_safely(url), reason }
}
```

### The pill over an error page

While an error page shows in a page's place, the page's pill in the pane
reads as the error page does, as Chrome's tab does over its own error
page (the Human, 2026-11-24): its title is where the load was going and
its detail what happened. The title is the host of the address on the
error page, with its port when the address names one (`localhost:9`,
`public.test:8443`), as the url parser writes it (an international name
in its ASCII form, as the pill's detail line gives any page's host). An
address with no host, or a `file:` one, is shown whole, as the error page
shows it (text typed that isn't an address, a `data:` link refused, a
local file that failed), cut to a title's length. The detail is the error
page's heading, its kind in the error page's own words: "This page was
blocked", "This connection isn't private", "This site can't be reached"
(both no connection and an unknown host, as the error page's heading
reads for both), "This page couldn't be loaded" (any other failure, and
a page WebKit swapped for a blank one), "This isn't an address", "This
address was refused" and "This link was refused". Nothing in it comes
from a page or from the engine's message.

So the pill never shows one site's title beside another's address: the
bar's field holds the error page's address while it shows (`main.md`,
"Refused addresses"), and the pill names the same place. For the same
reason it shows the error page's words alone: the page under it may be another site's. When
the error page goes (Back, a Reload that loads, a new address taken, a
commit under a failed load's) the pill is the page's own again. The
empty view's error page has no pill: it has no row.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ErrorPill {
    pub title: String,
    pub detail: String,
}

pub fn error_pill(refusal: &Refusal) -> ErrorPill {
    let title = match Url::parse(&refusal.address) {
        Ok(u) if u.scheme() != "file" => match (u.host_str(), u.port()) {
            (Some(host), Some(port)) => format!("{host}:{port}"),
            (Some(host), None) => host.to_string(),
            (None, _) => refusal.address.clone(),
        },
        _ => refusal.address.clone(),
    };
    ErrorPill { title: bounded_title(&title), detail: refusal.heading.to_string() }
}
```

`refuses_folder` says whether an address the user asked for is a
folder the engine would show nothing for: a `file:` URL naming a folder
on disk, where the platform's engine loads no folder (`loads_folders`
false: WKWebView on macOS, whose load of a folder fails before it
commits, so the row would hold nothing; M5 T20's B53). A macOS package
(an app, an `.rtfd` document, a bundle) is a folder on disk, which Finder
shows as one file; WKWebView loads nothing for it either, so it is
refused too, and the notice says "This can't be opened here", naming
neither. WebKitGTK shows a folder's listing, so on Linux nothing is
refused. An address that names no folder, or one that isn't there, is
left to the engine.

It is one decision for every way an address comes from the user, the
launcher's drop, the bar's and an address typed (M5 Q26), made in
`address_only`, below. A typed address reaches it through `user_address`;
a drop, a favorite and a history item reach it directly (`main.md`,
"Loading what the user asked for"). The refusal is a notice, as dropped
text that isn't an address is, since there is
no page to show in the row's place.

```rust
pub fn refuses_folder(url: &str, loads_folders: bool) -> bool {
    !loads_folders
        && Url::parse(url)
            .ok()
            .filter(|u| u.scheme() == "file")
            .and_then(|u| u.to_file_path().ok())
            .is_some_and(|p| p.is_dir())
}
```

## Searching from the address field

`search_or_address` is what the address field does with typed text (D215).
Text carrying a password is never a search, space or not: some word of it
holds `name:password@` before a host (`holds_password`), and it is an
address, refused for its credentials (D20) unless the trust switch's
passwords-in-addresses member is looser (`user_address`, below), so the
password never reaches the search engine (the Human, 2026-12-01). Other
text with a space is a search, always, even when it starts with a scheme.
Text without one is a search when it has no dot and no scheme, or when it
carries a user name but no password. `localhost`, an IP address, anything
with a scheme, and a single well-formed name typed with a port and a path
stay addresses, as does text that is empty after trimming. The strings are
the text with surrounding whitespace removed. Brave Search is the only
engine, and there is no setting for another.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Typed {
    Address(String),
    Search(String),
}

pub fn search_or_address(input: &str) -> Typed {
    let text = input.trim();
    if text.is_empty() || holds_password(text) || (!text.contains(char::is_whitespace) && stays_address(text)) {
        Typed::Address(text.to_string())
    } else {
        Typed::Search(text.to_string())
    }
}
```

`holds_password` reads each word of the text (split at whitespace) on
its own. A word with a scheme, as `has_scheme` recognises it, is parsed,
and holds a password when the URL has one: `https://user:pass@x`. If it
doesn't parse (`http://user:pass@`, with no host), the text after the
scheme and its slashes is read as a word without one, so a password
isn't searched for want of a host. A word
without one holds a password by `typed_password`, below: `user:pass@host`,
`admin:hunter2@router.local`. A password must be non-empty, as the URL
parser has it, so `user:@host x` and `bob@nas x` are searches. An `@` in a
path after the host is not in the typed authority, so
`example.com/a:b@c d` is a search. Every word is read, not only the first,
since a password typed anywhere in a search would be sent with it.

```rust
fn holds_password(text: &str) -> bool {
    text.split_whitespace().any(|word| {
        if !has_scheme(word) {
            return typed_password(word);
        }
        match Url::parse(word) {
            Ok(url) => url.password().is_some(),
            Err(_) => word.split_once(':').is_some_and(|(_, rest)| typed_password(rest.trim_start_matches(['/', '\\']))),
        }
    })
}
```

`stays_address` decides text with no space, by these rules in order:

- **A scheme.** Text that starts with one, as `has_scheme` recognises it,
  is an address: `http://x`, `file:///tmp`, `mailto:a@b.c`, `about:blank`,
  and `javascript:alert(1)`, which the policy then refuses (D20). A word,
  a colon and a word (`foo:bar`) has a scheme's form, so it is an address
  too. With a space none of these is reached: `HTTP: the definitive
  guide`, `About: me`, `javascript: tutorial` and `mailto: x` are
  searches, as the space says.
- **An `@` before the host.** Text whose typed authority (`typed_authority`)
  has an `@` is an address only when it carries a password
  (`typed_password`): `user:pass@host`, `user:pass@nas:8080` and
  `a@b:c@host` are addresses, refused for their credentials (D20) or
  opened, as the passwords-in-addresses member says (`user_address`),
  and are never sent to the search engine. A user
  name alone (`bob@nas`, `foo@bar`, `someone@example.com`) or nothing
  before the `@` (`@name`) is a search: it is most likely an e-mail
  address or a handle. An `@` in the path (`youtube.com/@channel`) is not
  in the authority, and doesn't count.
- **The host.** A host the URL parser reads as an IPv6 address was typed
  in brackets, and is an address. An IPv4 address has to be four numbers
  as typed (`looks_like_host`), the line `normalize_input` draws. The
  name `localhost`, with or without a port, is a loopback name
  (`viewer::is_loopback`), and an address. Any other single name is an
  address when typed with a port and a path (`nas:8080/admin`), which
  `normalize_input` gives `http://` as a local name (D78); with a port and
  no path (`nas:8080`, `chapter:12`, `error:404`) it is a search, and an
  intranet name with no path is reached with its scheme
  (`http://nas:8080`). So `price:100/month` is an address, which the
  Human accepted (2026-12-01). The name has to pass the check
  `normalize_input` makes (`looks_like_host`), or the address would only
  be refused: `-nas:8080/x` and `nas-:8080/x` are searches. Text holding
  a control character or a hidden one (`viewer::is_hidden`: zero-width
  characters, bidi controls and other format characters) never takes this
  route, since the parser drops some of them from the host and the name
  opened would not be the name shown: `nas`, U+200B, `:8080/x` is a
  search.
- **Otherwise** text with a dot is an address, and text without one a
  search.

```rust
fn stays_address(text: &str) -> bool {
    if has_scheme(text) {
        return true;
    }
    if typed_authority(text).contains('@') {
        return typed_password(text);
    }
    let url = Url::parse(&format!("http://{text}")).ok();
    let address = match url.as_ref().and_then(Url::host) {
        Some(Host::Ipv6(_)) => true,
        Some(host @ Host::Ipv4(_)) => looks_like_host(text, &host),
        Some(host @ Host::Domain(_)) => {
            crate::viewer::is_loopback(&host)
                || (port_and_path(text)
                    && looks_like_host(text, &host)
                    && !text.chars().any(|c| c.is_control() || crate::viewer::is_hidden(c)))
        }
        None => false,
    };
    address || text.contains('.')
}
```

`typed_password` says whether the typed authority carries a password: a
`:` in the text before its last `@`, with something after it. The URL
parser reads the same split, so it is the password the parsed URL has, and
the one the policy refuses. `port_and_path` says whether the typed host has
a port and the authority is followed by a path, a `/` (or a `\`, which the
parser reads as one).

```rust
fn typed_password(text: &str) -> bool {
    typed_authority(text)
        .rsplit_once('@')
        .and_then(|(userinfo, _)| userinfo.split_once(':'))
        .is_some_and(|(_, password)| !password.is_empty())
}

fn port_and_path(text: &str) -> bool {
    let authority = typed_authority(text);
    typed_host(text).1 && text[authority.len()..].starts_with(['/', '\\'])
}
```

`address_only` is the check a real address has always had, and the one a
drop, a favorite, a history item and a Home address still take: they stay
addresses (D215), and a password in them is always refused.
`user_address` is the address field. It asks
`search_or_address` first and, for a search, loads
`https://search.brave.com/search?q=` plus the text percent-encoded
(UTF-8, unreserved characters left as themselves). An address then takes
the same checks as `address_only`: not one `normalize_input` accepts, or
longer than `MAX_URL` once made, or the request policy refuses it as
typed (`viewer::check`, D20), or it is a folder the engine shows nothing
for (`refuses_folder`, with the platform's `loads_folders`). Text with a
space is an address only when it holds a password, and `normalize_input`
takes no text with a space, so it is refused for its credentials here,
with the reason the policy gives a password, whatever `passwords` says.
The policy
is asked first, so an address it refuses says the policy's reason. The
bound is on the URL made, since normalizing can lengthen the text
(non-ASCII in a path is percent-encoded), and the search URL is bounded
the same way.

`passwords` is the passwords-in-addresses member's form now (`true`,
looser). Looser, an address with no space carrying a password is judged
by the policy as if it had no name and password (`without_sign_in`), so
it is still refused for anything else (plain HTTP to a public host), and
is given back as typed, password and all; main then splits the sign-in
from it before anything loads or is kept (`split_sign_in`). A user name
with no password is refused for its credentials in either form: the
member is the password's.

```rust
pub fn address_only(input: &str, loads_folders: bool) -> Result<String, Refused> {
    let url = normalize_input(input).ok_or(Refused::NotAnAddress)?;
    accepted(url, loads_folders, false)
}

pub fn user_address(input: &str, loads_folders: bool, passwords: bool) -> Result<String, Refused> {
    match search_or_address(input) {
        Typed::Search(text) => {
            accepted(format!("https://search.brave.com/search?q={}", percent_encode(&text)), loads_folders, false)
        }
        Typed::Address(text) if text.contains(char::is_whitespace) => {
            Err(Refused::Policy(crate::viewer::Reason::Credentials))
        }
        Typed::Address(_) => {
            let url = normalize_input(input).ok_or(Refused::NotAnAddress)?;
            accepted(url, loads_folders, passwords)
        }
    }
}

fn accepted(url: String, loads_folders: bool, passwords: bool) -> Result<String, Refused> {
    if url.len() > MAX_URL {
        return Err(Refused::NotAnAddress);
    }
    let judged = if passwords { without_sign_in(&url) } else { url.clone() };
    if let crate::viewer::Decision::Refuse(reason) = crate::viewer::check(&judged, true) {
        return Err(Refused::Policy(reason));
    }
    if refuses_folder(&url, loads_folders) {
        return Err(Refused::Folder);
    }
    Ok(url)
}

fn percent_encode(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    for b in text.bytes() {
        match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'.' | b'_' | b'~' => out.push(b as char),
            _ => out.push_str(&format!("%{b:02X}")),
        }
    }
    out
}
```

### A password typed in an address, looser

An address the field opened with a password in it (the
passwords-in-addresses member looser) is never loaded as it is: WebKit
would commit it with its name and password, and the field, the lane,
`navigator.toml`, `history.toml` and a favorite would hold the password
(probed on WebKitGTK, 2026-12-04). `split_sign_in` takes the sign-in out
of it: the address with no name and password, which is all that is
loaded, shown and kept, and the name and password (decoded from the
URL's percent-encoding), with the origin they were typed for
(`TypedSignIn`). An address with no password gives no sign-in, and comes
back as it was. `without_sign_in` is the address alone, which is also
what the policy judges (`accepted`).

Its `Debug` names the origin only: the name and password are written
as `<hidden>`, so no log or panic message can carry them.

```rust
#[derive(Clone, PartialEq, Eq)]
pub struct TypedSignIn {
    scheme: String,
    host: String,
    port: Option<u16>,
    pub name: String,
    pub password: String,
}

impl std::fmt::Debug for TypedSignIn {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("TypedSignIn")
            .field("scheme", &self.scheme)
            .field("host", &self.host)
            .field("port", &self.port)
            .field("name", &"<hidden>")
            .field("password", &"<hidden>")
            .finish()
    }
}

pub fn split_sign_in(url: &str) -> (String, Option<TypedSignIn>) {
    let Ok(mut parsed) = Url::parse(url) else { return (url.to_string(), None) };
    let Some(password) = parsed.password().map(percent_decode) else { return (url.to_string(), None) };
    let sign_in = TypedSignIn {
        scheme: parsed.scheme().to_string(),
        host: bare_host(parsed.host_str().unwrap_or_default()),
        port: parsed.port_or_known_default(),
        name: percent_decode(parsed.username()),
        password,
    };
    let _ = parsed.set_username("");
    let _ = parsed.set_password(None);
    (parsed.into(), Some(sign_in))
}

fn without_sign_in(url: &str) -> String {
    split_sign_in(url).0
}
```

`password_would_open` says whether typed text, refused at the safer
form, would open at the looser one with a sign-in: so the refusal is the
member's, and its notice can offer Settings (`NoticeKind::PasswordRefused`).
Text with a space, a user name with no password, and an address the
policy refuses for anything else would be refused either way.

```rust
pub fn password_would_open(input: &str, loads_folders: bool) -> bool {
    user_address(input, loads_folders, true).is_ok_and(|url| split_sign_in(&url).1.is_some())
}

fn percent_decode(text: &str) -> String {
    let bytes = text.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        let hex = |b: u8| (b as char).to_digit(16);
        match (bytes[i], bytes.get(i + 1).copied().and_then(hex), bytes.get(i + 2).copied().and_then(hex)) {
            (b'%', Some(h), Some(l)) => {
                out.push((h * 16 + l) as u8);
                i += 3;
            }
            (b, _, _) => {
                out.push(b);
                i += 1;
            }
        }
    }
    String::from_utf8_lossy(&out).into_owned()
}

fn bare_host(host: &str) -> String {
    host.trim_start_matches('[').trim_end_matches(']').to_ascii_lowercase()
}
```

`answers` says whether a request for a sign-in is one the typed sign-in
answers: to the origin it was typed for, the scheme, host and port the
engine reports for the request (an IPv6 host with or without its
brackets, any case). A port the engine reports as none or 0 is the
scheme's default, and the typed one is the URL parser's (`http://host/`
port 80): WebKitGTK reports a request on the default port as 0 (found at
review, 2026-12-04), so the two are compared as the ports they mean. A
port 0 typed (`http://u:p@host:0/`) is no port anything is served on,
and answers nothing (review, 2026-12-04).

`site` is where the sign-in went, as the address really names it: its
host (IPv6 in brackets) and its port when that isn't the scheme's
default. `name_shown` is the user name with every control, hidden or
line-breaking character (`viewer::is_hidden`, U+2028 and U+2029 among
the line breaks) written as its code (`\u{202e}`), so a name can't
reorder, hide or break the words around it. Both are for the notice that
says the sign-in was sent (`NoticeKind::SignInSent`); the password is
never shown.

```rust
fn default_port(scheme: &str) -> Option<u16> {
    match scheme.to_ascii_lowercase().as_str() {
        "http" | "ws" => Some(80),
        "https" | "wss" => Some(443),
        _ => None,
    }
}

impl TypedSignIn {
    pub fn answers(&self, scheme: &str, host: &str, port: Option<u16>) -> bool {
        let reported = port.filter(|p| *p != 0).or_else(|| default_port(scheme));
        self.port != Some(0)
            && self.scheme.eq_ignore_ascii_case(scheme)
            && self.host == bare_host(host)
            && self.port.or_else(|| default_port(scheme)) == reported
    }

    pub fn site(&self) -> String {
        let host = if self.host.contains(':') { format!("[{}]", self.host) } else { self.host.clone() };
        match self.port.filter(|p| Some(*p) != default_port(&self.scheme)) {
            Some(port) => format!("{host}:{port}"),
            None => host,
        }
    }

    pub fn name_shown(&self) -> String {
        self.name
            .chars()
            .map(|c| if c.is_control() || crate::viewer::is_hidden(c) || matches!(c, '\u{2028}' | '\u{2029}') { format!("\\u{{{:x}}}", c as u32) } else { c.to_string() })
            .collect()
    }
}
```

## What the address field suggests

`suggest` is the list under the address field while the user types
(D216). It filters the history (only the visits the trust settings
recorded, which is all `History` holds), the favorites and the open
lanes, on this machine: nothing is fetched. A page matches when the
query is in its title or its address, ignoring case. Best fit is first:
an address prefix (the address, or the address after its scheme, starts
with the query) beats a title word-start (the query starts at the
beginning of the title or after whitespace) beats a substring. A tie
goes to the most recent visit, and then a favorite before a page that is
only history or only open. A page with no visit is the oldest. The same
address is listed once, in the form a favorite stores it when it has one
(`favorite_address`), at most `limit` rows. The last row is
`Search Brave for "<query>"` when the query is a search by D215, and it
counts toward the limit. Empty text suggests nothing. A page with no
address, or a new document's or a page's source's
(`markdown::made_this_run`, whose address opens nothing), is never
suggested.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Suggestion {
    Page { url: String, title: String },
    Search(String),
}

impl Suggestion {
    pub fn line(&self) -> String {
        match self {
            Suggestion::Search(query) => format!("Search Brave for \"{query}\""),
            Suggestion::Page { title, url } => {
                if title.is_empty() {
                    url.clone()
                } else {
                    title.clone()
                }
            }
        }
    }
}

struct Found {
    title: String,
    at: u64,
    favorite: bool,
}

pub fn suggest(input: &str, history: &History, favorites: &Favorites, open_lanes: &Navigator, limit: usize) -> Vec<Suggestion> {
    let query = input.trim();
    if query.is_empty() || limit == 0 {
        return Vec::new();
    }
    let mut found: std::collections::HashMap<String, Found> = std::collections::HashMap::new();
    for visit in history.visits() {
        remember(&mut found, &visit.url, visit.title.as_deref().unwrap_or(""), visit.at, false);
    }
    for entry in favorites.entries() {
        for page in entry {
            remember(&mut found, &page.url, &page.title, 0, true);
        }
    }
    for row in open_lanes.rows() {
        for page in &row.pages {
            remember(&mut found, &page.url, &page.title, 0, false);
        }
    }
    let mut ranked: Vec<(u8, Found, String)> = found
        .into_iter()
        .filter_map(|(url, item)| match_tier(&url, &item.title, query).map(|tier| (tier, item, url)))
        .collect();
    ranked.sort_by(|a, b| a.0.cmp(&b.0).then(b.1.at.cmp(&a.1.at)).then(b.1.favorite.cmp(&a.1.favorite)).then(a.2.cmp(&b.2)));
    let show_search = matches!(search_or_address(query), Typed::Search(_));
    let room = if show_search { limit.saturating_sub(1) } else { limit };
    let mut out: Vec<Suggestion> = ranked
        .into_iter()
        .take(room)
        .map(|(_, item, url)| Suggestion::Page { url, title: item.title })
        .collect();
    if show_search {
        out.push(Suggestion::Search(query.to_string()));
    }
    out
}

fn remember(found: &mut std::collections::HashMap<String, Found>, url: &str, title: &str, at: u64, favorite: bool) {
    if url.is_empty() || crate::viewer::markdown::made_this_run(url) {
        return;
    }
    let url = favorite_address(url).unwrap_or_else(|| url.to_string());
    match found.get_mut(&url) {
        Some(have) => {
            if at > have.at {
                have.at = at;
                if !title.is_empty() {
                    have.title = title.to_string();
                }
            } else if have.title.is_empty() && !title.is_empty() {
                have.title = title.to_string();
            }
            if favorite {
                have.favorite = true;
            }
        }
        None => {
            found.insert(url, Found { title: title.to_string(), at, favorite });
        }
    }
}

fn match_tier(url: &str, title: &str, query: &str) -> Option<u8> {
    let url = url.to_lowercase();
    let title = title.to_lowercase();
    let query = query.to_lowercase();
    if address_prefix(&url, &query) {
        Some(0)
    } else if title_word_start(&title, &query) {
        Some(1)
    } else if url.contains(&query) || title.contains(&query) {
        Some(2)
    } else {
        None
    }
}

fn address_prefix(url: &str, query: &str) -> bool {
    if url.starts_with(query) {
        return true;
    }
    let Some((scheme, rest)) = url.split_once(':') else { return false };
    let scheme_ok = !scheme.is_empty() && scheme.chars().all(|c| c.is_ascii_alphanumeric() || "+-.".contains(c));
    scheme_ok && rest.trim_start_matches('/').starts_with(query)
}

fn title_word_start(title: &str, query: &str) -> bool {
    if query.is_empty() {
        return false;
    }
    title.match_indices(query).any(|(at, _)| at == 0 || title[..at].chars().next_back().is_some_and(char::is_whitespace))
}
```

The best row is also completed in the field (D216), and only when it is
a page whose address, with its scheme taken off, starts with the typed
text. The comparison ignores ASCII case, one character at a time. What
the field adds is the rest of that stored address, in the address's own
casing, so typing replaces it and the typed letters stay as they were.
A search row is never completed, nor is a page the typed text does not
begin, nor an exact match, which has nothing to add. Nothing is fetched
to decide this.

```rust
pub fn inline_completion(input: &str, suggestions: &[Suggestion]) -> Option<String> {
    let Suggestion::Page { url, .. } = suggestions.first()? else { return None };
    let bare: Vec<char> = without_scheme(url).chars().collect();
    let typed: Vec<char> = input.chars().collect();
    if typed.is_empty() || bare.len() <= typed.len() {
        return None;
    }
    let same = typed.iter().zip(bare.iter()).all(|(a, b)| a.eq_ignore_ascii_case(b));
    same.then(|| bare[typed.len()..].iter().collect())
}

fn without_scheme(url: &str) -> &str {
    match url.split_once(':') {
        Some((scheme, rest)) if !scheme.is_empty() && scheme.chars().all(|c| c.is_ascii_alphanumeric() || "+-.".contains(c)) => {
            rest.trim_start_matches('/')
        }
        _ => url,
    }
}
```

`shown_safely` escapes what could make the text show other than it reads:
control characters (Unicode's `Cc`, C0 and C1) and the bidi formatting
characters (the marks U+061C, U+200E and U+200F, the embeddings and
overrides U+202A to U+202E, and the isolates U+2066 to U+2069), each as
its UTF-8 bytes percent-encoded, as a URL writes them. That is the form
the URL parser already gives them in a path, so an address the policy
refused reads the same, and it is what Chrome's address bar does: it
leaves such characters escaped rather than show them (its URL formatter's
unescaping rules). A right-to-left override can then neither reorder the
field nor our error page. Every other character, any script's letters
included, is kept.

```rust
fn shown_safely(text: &str) -> String {
    let unsafe_char = |c: char| {
        c.is_control() || matches!(c, '\u{061C}' | '\u{200E}' | '\u{200F}' | '\u{202A}'..='\u{202E}' | '\u{2066}'..='\u{2069}')
    };
    let mut out = String::with_capacity(text.len());
    for c in text.chars() {
        if unsafe_char(c) {
            let mut bytes = [0; 4];
            for b in c.encode_utf8(&mut bytes).bytes() {
                out.push_str(&format!("%{b:02X}"));
            }
        } else {
            out.push(c);
        }
    }
    out
}
```

## The UI's state

`Ui` is what the UI holds for main between events: the rows, which also
hold whether the pane is open (`Navigator::pane`, kept in the file), the
pane's notice (a damaged navigator file, or a save that
failed), kept until the user acts in the pane, and what the layout and the
bar's state are computed with:

- `last_bar`, the last state sent to the bar, so an unchanged state isn't
  sent again;
- `notices`, the notices still open and their order (`Notices`, under
  "The notices"), which main changes directly; `right_open`, whether
  the right pane is open, closed at every launch, and `right_tab`, the
  tab it shows, or showed last, Notices at every launch (both in memory
  only, under "The right pane"); `last_notices`, the
  last state sent to the right pane's notices, so an unchanged one isn't sent
  again; and `launch_unread`, whether At launch couldn't be read at
  launch and hasn't been set since, the trust-at-launch notice's
  condition (the older settings file's open questions are the
  settings' own, `Settings::ask`);
- `downloads`, the downloads list (below), which main changes directly;
  the right pane's Downloads tab shows it.
- `errors`, the pill of each page shown under an error page (`ErrorPill`),
  by page id, for as long as main shows the error page (`set_error`).
- `popup`, which of the ☰ menu, Clear Browsing Data… and Keyboard
  Shortcuts is open, if one is (D180; `open_popup`, under "The keys"),
  and `menu_level`, the ☰ menu's submenu shown, by its title, or `None`
  for its top level (`open_submenu`).
- `settings`, what the user set in the Settings window (D180, D198,
  under "The settings"), which main reads from `settings.toml` at launch
  (`start_with`) and changes there (`set_settings`); its zoom is the
  default zoom. Whether the window is open is main's, which holds the
  window (`main.md`, "The settings");
- `favorites`, the pages the user starred (M6 T16, under "The
  favorites"), which main reads from `favorites.toml` at launch and
  changes from the star, the launcher and the pane's Favorites tab, and
  `titled`, the address each page's title was reported at, which the
  star's title is checked by;
- `history_filter`, `history_limit` and `favorites_filter`, the pane's
  History and Favorites tabs' filters and how much of the history it is
  sent, and `history_cache`, the History tab's list as last worked out
  (M6 T36, under "The pane's History and Favorites tabs"), in memory
  only;
- `pane_handled`, the number of the last numbered pane message handled,
  for the pane's state;
- `find`, the find bar (under "The find bar");
- `suggest`, the list under the address field while the user is typing
  (D216): the text they typed, the rows `suggest` ranked (at most
  `SUGGEST_LIMIT`), the inline completion, which row is highlighted and
  whether the arrows have moved to it. It is absent while the list is
  closed. The best row starts highlighted, and a Return that has not
  moved still opens the field's text;
- `drag`, whether a press or a drag in the pane is going on, as far as
  main has heard, `preview`, the drop it shows, if it shows one (the
  Human's ruling S4; `preview_drop`, below), and `told_end`, whether main
  ended one the pane hasn't been told of yet (`end_drag_here`).

A `Ui` starts from the navigator as read, with the pane as the file left
it, and with the notice reading it left; if there is one, the pane opens
so that the user sees it. Main changes the
fields only through the methods below: `toggle_pane` opens or closes the
pane; `set_pane_notice` sets the pane's
notice, or drops it when given an empty one; `set_pane_handled` sets the
number of the last numbered pane message handled, for the pane's state;
`open_right` opens the right pane at a tab and `close_right` closes it,
each saying whether that changed anything, and `right_open` and
`right_tab` say whether it is open and at which tab; `forget_bar` and
`forget_notices` forget the last state sent to the bar or to the notice
pane, when its page has just loaded and has to be sent its state whatever
it is; and `notices_state` is the right pane's notices' state, `None` when it is
the one last sent.

What the suggestion list holds while it is open (D216), and the two
states main sends: the rows to the list's own view, and the completion
to the address field. A page's row carries its address so the list can
show it; a search row carries none. `moved` is whether ↑ or ↓ has left
the best row, which is where the highlight starts.

```rust
struct Suggesting {
    query: String,
    rows: Vec<Suggestion>,
    suffix: String,
    highlight: usize,
    moved: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct SuggestRowState {
    pub line: String,
    pub url: String,
    pub search: bool,
    pub selected: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct SuggestListState {
    pub rows: Vec<SuggestRowState>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct SuggestFieldState {
    pub query: String,
    pub suffix: String,
    pub open: bool,
    pub moved: bool,
}
```

```rust
pub struct Ui {
    pub rows: Navigator,
    pub downloads: DownloadList,
    pane_notice: String,
    pane_handled: u64,
    last_bar: Option<ChromeState>,
    pub notices: Notices,
    right_open: bool,
    right_tab: RightTab,
    last_notices: Option<NoticesState>,
    pub launch_unread: bool,
    pub find: FindBar,
    errors: std::collections::HashMap<String, ErrorPill>,
    popup: Option<Popup>,
    menu_level: std::cell::Cell<Option<&'static str>>,
    pub settings: Settings,
    pub favorites: Favorites,
    titled: std::collections::HashMap<String, String>,
    history_filter: String,
    history_limit: usize,
    history_cache: std::cell::RefCell<Option<(HistoryKey, PaneHistory)>>,
    favorites_filter: String,
    drag: bool,
    preview: Option<PaneMessage>,
    told_end: std::cell::Cell<bool>,
    suggest: Option<Suggesting>,
    as_table: std::collections::HashMap<String, (String, JsonView)>,
    pub caches_off: bool,
    pub caches_available: bool,
    pub agents: std::collections::HashMap<String, UserAgent>,
}

impl Ui {
    pub fn new(mut rows: Navigator, notice: String) -> Ui {
        if !notice.is_empty() {
            rows.set_pane(true);
        }
        Ui {
            rows,
            downloads: DownloadList::default(),
            pane_notice: notice,
            pane_handled: 0,
            last_bar: None,
            notices: Notices::default(),
            right_open: false,
            right_tab: RightTab::Notices,
            last_notices: None,
            launch_unread: false,
            find: FindBar::default(),
            errors: std::collections::HashMap::new(),
            popup: None,
            menu_level: std::cell::Cell::new(None),
            settings: Settings::default(),
            favorites: Favorites::default(),
            titled: std::collections::HashMap::new(),
            history_filter: String::new(),
            history_limit: HISTORY_PAGE,
            history_cache: std::cell::RefCell::new(None),
            favorites_filter: String::new(),
            drag: false,
            preview: None,
            told_end: std::cell::Cell::new(false),
            suggest: None,
            as_table: std::collections::HashMap::new(),
            caches_off: false,
            caches_available: true,
            agents: std::collections::HashMap::new(),
        }
    }

    pub fn pane_open(&self) -> bool {
        self.rows.pane()
    }

    pub fn toggle_pane(&mut self) {
        self.rows.set_pane(!self.rows.pane());
    }

    pub fn set_pane_notice(&mut self, notice: String) {
        self.pane_notice = notice;
    }

    pub fn set_pane_handled(&mut self, handled: u64) {
        self.pane_handled = handled;
    }

    pub fn open_right(&mut self, tab: RightTab) -> bool {
        let changed = !self.right_open || self.right_tab != tab;
        self.right_open = true;
        self.right_tab = tab;
        changed
    }

    pub fn close_right(&mut self) -> bool {
        std::mem::replace(&mut self.right_open, false)
    }

    pub fn right_open(&self) -> bool {
        self.right_open
    }

    pub fn right_tab(&self) -> RightTab {
        self.right_tab
    }

    pub fn forget_bar(&mut self) {
        self.last_bar = None;
    }

    pub fn forget_notices(&mut self) {
        self.last_notices = None;
    }

    pub fn notices_state(&mut self) -> Option<NoticesState> {
        let state = self.notices.state();
        if self.last_notices.as_ref() == Some(&state) {
            return None;
        }
        self.last_notices = Some(state.clone());
        Some(state)
    }

    pub fn suggest_open(&self) -> bool {
        self.suggest.as_ref().is_some_and(|s| !s.rows.is_empty())
    }

    // Replaces the list for a new query (D216). The best row is
    // highlighted and the arrows have not moved. Says whether the list
    // opened or closed.
    pub fn set_suggest(&mut self, query: &str, rows: Vec<Suggestion>, suffix: String) -> bool {
        let was = self.suggest_open();
        self.suggest = Some(Suggesting { query: query.to_string(), rows, suffix, highlight: 0, moved: false });
        was != self.suggest_open()
    }

    // The list for the text the field sent (D216): main calls this for
    // each `suggest` from the bar. Empty text closes it: the bar
    // sends it to close a list, and `parse` reads text past `MAX_URL` as
    // empty. Other text replaces it with the rows `suggest` finds among
    // the history, the favorites and the open lanes, and their inline
    // completion. Says whether the list opened or closed.
    pub fn type_suggest(&mut self, input: &str, history: &History) -> bool {
        if input.is_empty() {
            return self.close_suggest();
        }
        let rows = suggest(input, history, &self.favorites, &self.rows, SUGGEST_LIMIT);
        let suffix = inline_completion(input, &rows).unwrap_or_default();
        self.set_suggest(input, rows, suffix)
    }

    // Moves the highlight by one row and marks it moved (D216). The
    // ends stay put. Says whether a list was open to move.
    pub fn move_suggest(&mut self, by: i32) -> bool {
        let Some(list) = self.suggest.as_mut().filter(|s| !s.rows.is_empty()) else { return false };
        let last = list.rows.len() - 1;
        list.highlight = (list.highlight as i32 + by).clamp(0, last as i32) as usize;
        list.moved = true;
        true
    }

    // Closes the list (D216). Says whether it was open.
    pub fn close_suggest(&mut self) -> bool {
        let was = self.suggest_open();
        self.suggest = None;
        was
    }

    pub fn suggest_field(&self) -> Option<SuggestFieldState> {
        let list = self.suggest.as_ref()?;
        Some(SuggestFieldState {
            query: list.query.clone(),
            suffix: list.suffix.clone(),
            open: !list.rows.is_empty(),
            moved: list.moved,
        })
    }

    pub fn suggest_list(&self) -> SuggestListState {
        let Some(list) = self.suggest.as_ref() else { return SuggestListState { rows: Vec::new() } };
        let rows = list
            .rows
            .iter()
            .enumerate()
            .map(|(i, row)| {
                let (url, search) = match row {
                    Suggestion::Page { url, .. } => (url.clone(), false),
                    Suggestion::Search(_) => (String::new(), true),
                };
                SuggestRowState { line: row.line(), url, search, selected: i == list.highlight }
            })
            .collect();
        SuggestListState { rows }
    }

    // The row ↑↓ has moved to (D216), if it has moved.
    pub fn moved_suggestion(&self) -> Option<Suggestion> {
        let list = self.suggest.as_ref()?;
        list.moved.then(|| list.rows.get(list.highlight).cloned()).flatten()
    }

    // The row `suggest-open` opens (D216): the row ↑↓ moved to, when the
    // list is for `typed`, the text the field holds. `None` is Return on
    // the typed text: no row moved, the list closed, or it is another
    // text's.
    pub fn chosen_suggestion(&self, typed: &str) -> Option<Suggestion> {
        self.suggest.as_ref().filter(|s| s.query == typed)?;
        self.moved_suggestion()
    }

    pub fn suggest_at(&self, index: usize) -> Option<Suggestion> {
        self.suggest.as_ref()?.rows.get(index).cloned()
    }

    // The row the field's inline completion stands for (D216), when
    // `shown` is still the query and the completion held for it and the
    // arrows have not moved: the best row, a page.
    pub fn completed_suggestion(&self, shown: &str) -> Option<Suggestion> {
        let list = self.suggest.as_ref()?;
        if list.moved || list.suffix.is_empty() || shown.len() != list.query.len() + list.suffix.len() {
            return None;
        }
        if !(shown.starts_with(&list.query) && shown.ends_with(&list.suffix)) {
            return None;
        }
        match list.rows.first()? {
            row @ Suggestion::Page { .. } => Some(row.clone()),
            Suggestion::Search(_) => None,
        }
    }
}
```

`layout` is the arrangement (`arrange`) for a window of this size:
the bar, the popup's open menu or panel over everything
(`popup_panel`, for this system), the pane if open, the right pane over
the pages' right edge if open (`right_open`, `notices_panel`), and the selected
row's page (the one a drag's drop would select, while the pane previews
it: "What the viewers show during a drag", below), full width, or its pages
side by side at the row's split (`Navigator::split`), the find bar over
its page while it is open for the focused page (`find_bar`), with a
divider between each two (D37, D39, D177). The split is the row's own: it
starts in equal shares (`equal_edges`), is kept while the row's pages stay
as they are, so selecting another row and this one again keeps it, and so
does a restart (the file saves it, under "The file"), and goes back to
equal shares when a page joins the row, leaves it or moves within it
(`Row::dividers`).

Each motion of a drag of a divider (`drag_divider`, the divider named by
its place, 0 the leftmost) moves that divider alone so it is centred on
the pointer, as far as its two neighbours keep their minimum width
(`edge_at`), sets the selected row's split to it (`Navigator::set_split`),
and says whether the split moved, so that main arranges the views again.
Main places dividers only between shown pages, so there is no drag of a
divider the row hasn't; one that comes anyway, from a divider just
hidden, changes nothing.

```rust
impl Ui {
    pub fn layout(&mut self, window_width: u32, window_height: u32) -> Arrangement {
        let trial = self.previewed();
        let rows = trial.as_ref().unwrap_or(&self.rows);
        let content = match rows.shown().len() {
            0 => Content::None,
            1 => Content::Single,
            _ => Content::Split { edges: rows.split() },
        };
        let popup = self.popup_place(window_width, window_height);
        let suggest = self.suggest_open().then(|| suggest_panel(window_width));
        let notices = self.right_open.then(|| notices_panel(window_width, window_height));
        let a = arrange(window_width, window_height, self.pane_open(), content);
        let focused = rows.focused_page().map(|p| p.id.as_str());
        let find = self.find.page().filter(|&p| Some(p) == focused).and_then(|_| rows.focus_at()).and_then(|(_, at)| a.pages.get(at)).map(|&r| find_bar_beside(r, notices));
        Arrangement { find, popup, suggest, notices, ..a }
    }

    pub fn drag_divider(&mut self, window_width: u32, divider: usize, x: f64) -> bool {
        let mut edges = self.rows.split();
        let Some(&old) = edges.get(divider) else { return false };
        let area = arrange(window_width, 0, self.pane_open(), Content::None).area;
        let edge = edge_in(area, &edges, divider, x);
        edges[divider] = edge;
        edge != old && self.rows.set_split(edges)
    }
}
```

`equal_edges` is the split of `n` pages in equal shares (D177): the edge
after the k-th page at k/n. A single page, or none, has no edge.

```rust
fn equal_edges(n: usize) -> Vec<f64> {
    (1..n).map(|k| k as f64 / n as f64).collect()
}
```

### What the viewers show during a drag

While a page or a lane is dragged in the pane, the viewers show what its
drop would make (the Human's ruling S4, 2026-11-24): the pane says which
drop it shows as the drag begins and each time that changes
(`PaneMessage::Preview`), and `preview_drop` keeps it, or none while the
drag shows none (back where it began, or the pointer outside the pane),
and notes that a drag is going on (`dragging`); it says whether what
the viewers show may have changed. A press on a row (S3) counts as one
from the press on (`begin_press`, no drop shown): what it selected isn't
built until it is over either. `end_drag` ends it, saying whether one
was going on: main calls it for every other message from the pane (a
drop, a drag ended without one, a refused drop, anything else).
`end_drag_here` is main ending one on its own, the pane not having said
so: when the window loses the keyboard, where a release may have gone
unseen, and when the user acts anywhere but the pane (the bar, a
command, a press elsewhere), which a press in the pane can't outlast,
so no lost message can leave the keyboard withheld and nothing built.
The pane is told in the next state it is sent (`PaneState::ended`, which
main takes with `take_drag_ended`), and ends its drag as Escape would.
While a drag goes on the keyboard isn't moved and no view is built
(`main.md`); once it ends, main builds what is shown. `previewed` is the navigator the drop would
make: a `trial` of the rows with the drop made on it
(`Navigator::apply_drop`), or none while no drop is kept, or the one kept
no longer applies (a page or row it names has gone since). It is worked
out again from the rows at each arrangement, so a change to the rows
during the drag (a page closing itself) is in it, and a drop that no
longer applies shows the rows as they are. The layout, the outline and
main's arrangement read it (`on_screen`: the pages shown, in order, and the
one focused); nothing else does, so the pane, the bar, the keys and the
file all go on with the rows as they are. The drop the pane sends at the
release makes the same change on the rows themselves, so what was
previewed is what is then shown; the preview ends with it.

What the drop would make is the navigator's own rule (D179), and so is
the row then shown: the pressed row is the selected one (S3), so a lone
page joining another row shows that row with the page in its place, as
the pair or row of three it would become; a page joining from a row of
several, or going out of one into a new row, leaves that row selected,
so it is shown without the page; a page reordered in its row shows the
row in its new order; and a row or a section moved, or a lone page's row,
shows the same row as before, which is still the one selected: a lane
that isn't shown can't be dragged without being selected first. A lane
added from History or Favorites is drawn on the trial only (D218): the
viewers show its pages as placeholder cards, and the rows stay on the
lane that was already selected.

```rust
impl Ui {
    pub fn preview_drop(&mut self, drop: Option<PaneMessage>) -> bool {
        let drop = drop.filter(PaneMessage::is_drop);
        let changed = !self.drag || self.preview != drop;
        self.drag = true;
        self.preview = drop;
        changed
    }

    pub fn begin_press(&mut self) {
        self.drag = true;
        self.preview = None;
    }

    pub fn end_drag(&mut self) -> bool {
        let was = self.drag;
        self.drag = false;
        self.preview = None;
        was
    }

    pub fn end_drag_here(&mut self) -> bool {
        let was = self.end_drag();
        if was {
            self.told_end.set(true);
        }
        was
    }

    pub fn take_drag_ended(&self) -> bool {
        self.told_end.replace(false)
    }

    pub fn dragging(&self) -> bool {
        self.drag
    }

    pub fn previewed(&self) -> Option<Navigator> {
        let drop = self.preview.as_ref()?;
        let mut trial = self.rows.trial();
        if !trial.apply_drop(drop) {
            return None;
        }
        // D218: the added lane is drawn for the drag, and only here. The
        // drop itself leaves the row that was selected, so the release
        // does not load the new pages.
        if matches!(drop, PaneMessage::AddLane { .. }) {
            let known: Vec<String> = self.rows.rows().iter().map(|r| r.id.clone()).collect();
            let added = trial.rows().into_iter().find(|r| !known.iter().any(|k| k == &r.id)).map(|r| r.id.clone());
            if let Some(id) = added {
                trial.select(&id);
            }
        }
        Some(trial)
    }

    pub fn on_screen(&self) -> (Vec<String>, Option<String>) {
        let trial = self.previewed();
        let rows = trial.as_ref().unwrap_or(&self.rows);
        (rows.shown(), rows.focused_page().map(|p| p.id.clone()))
    }
}
```

A shown page with no view of its own (one not run since launch: rows wait
unloaded, D54; or one whose view couldn't be built) is drawn as a
placeholder card in its place, so a drag never builds a view to show what
its drop would make: a page or a shell starts only once the press or the
drag is over (main builds what is then shown), never because a drag
passed over it, so a card is up only during a press or a drag. `card_places` is each such
place: the page and its rectangle, for the pages `viewless` names, in the
order shown. A page under an error page has that page in its place, not
a card. `card` is what its card shows (`Card`): the page's title and the line
under it, both as its pill has them (`pane`, under "The state sent to
the views"): a web page's host, or "Local file", never its full address
(the Human, 2026-12-04), and for any other page its kind. Like the
pill, it has no icon (D170), and nothing is fetched for it. A
card for a lane the drag is adding (D218) reads that lane from the
preview, since those pages are not in the rows until the drop.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Card {
    pub title: String,
    pub detail: String,
}

pub fn card_places(shown: &[String], places: &[Rect], viewless: impl Fn(&str) -> bool) -> Vec<(String, Rect)> {
    shown.iter().zip(places).filter(|(id, _)| viewless(id)).map(|(id, &r)| (id.clone(), r)).collect()
}

impl Ui {
    pub fn card(&self, id: &str) -> Option<Card> {
        let trial = self.previewed();
        let p = trial.as_ref().and_then(|n| n.page(id)).or_else(|| self.rows.page(id))?;
        Some(Card { title: pill_title(p), detail: pill_detail(p) })
    }
}
```

### The active viewer's outline

The active viewer, the focused page of the selected row (D38, D176), is
shown by a grey outline around its place, `OUTLINE_WIDTH` pixels wide,
drawn just inside the place's edges and over the view (the wrapper draws
it, `Container::outline`): in a row of one, two or three alike, so it is
always where the keys go. The others are not dimmed and have no name strip
(D176). `outline` is the outline for an arrangement, or none when nothing
is shown.

It is one grey, chosen from the background of what it outlines (the
Human, T1 round 2): dark grey (`OUTLINE_ON_LIGHT`) on a light background,
light grey (`OUTLINE_ON_DARK`) on a dark one; greys only. Every view has a
background main can name, so there is no case where it is unknown:

- our terminal, its own dark ground (`TERMINAL_BACKGROUND`, the terminal
  page's `--bg`);
- a web page, and our own pages (the launcher, an error page), the colour
  the engine reports for it (`wrapper::read_background`): on macOS
  WebKit's colour for under the page, which it takes from the page; on
  Linux the page's own background colour, whatever space it is written
  in, laid over what is under it by its alpha (`page_background`): the
  view's own background, white for a web view (`VIEW_BACKGROUND`, also
  taken until the engine has answered), or, for a page that asks for a
  dark scheme (`color-scheme`), the engine's dark ground (`DARK_CANVAS`).
  A page whose background is an image or a gradient is outlined for the
  colour the engine reports for it, whatever is drawn over that.

```rust
pub const OUTLINE_WIDTH: u32 = 2;
pub const OUTLINE_ON_LIGHT: f64 = 0.35;
pub const OUTLINE_ON_DARK: f64 = 0.80;
pub const TERMINAL_BACKGROUND: [u8; 3] = [0x18, 0x18, 0x18];
pub const VIEW_BACKGROUND: [u8; 3] = [0xff, 0xff, 0xff];
pub const DARK_CANVAS: [u8; 3] = [0x1e, 0x1e, 0x1e];
```

```rust
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Outline {
    pub rect: Rect,
    pub grey: f64,
}
```

```rust
impl Ui {
    pub fn outline(&self, a: &Arrangement, background: [u8; 3]) -> Option<Outline> {
        let trial = self.previewed();
        let (_, at) = trial.as_ref().unwrap_or(&self.rows).focus_at()?;
        Some(Outline { rect: *a.pages.get(at)?, grey: outline_grey(background) })
    }
}
```

A background is light when its relative luminance, as WCAG reckons it
from sRGB (`luminance`), is at least `LIGHT_FROM`, about a mid grey's: the
dark grey outline shows on it; below that, the light grey does.

```rust
pub const LIGHT_FROM: f64 = 0.2;

pub fn outline_grey(background: [u8; 3]) -> f64 {
    if luminance(background) >= LIGHT_FROM { OUTLINE_ON_LIGHT } else { OUTLINE_ON_DARK }
}

pub fn luminance(rgb: [u8; 3]) -> f64 {
    let linear = |c: u8| {
        let c = c as f64 / 255.0;
        if c <= 0.04045 { c / 12.92 } else { ((c + 0.055) / 1.055).powf(2.4) }
    };
    0.2126 * linear(rgb[0]) + 0.7152 * linear(rgb[1]) + 0.0722 * linear(rgb[2])
}
```

`page_background` is a page's background from what its script answered
(`wrapper/linux.md`, "A view's background"): `rgba`, its colour painted to
one pixel, with its alpha, or none; and `dark`, whether the page asks for
a dark scheme. What is under the page is the view's own background
(`view`), or the engine's dark ground for a dark-scheme page; the
page's colour is laid over it, weighted by its alpha, so an opaque colour
is itself and a transparent one leaves what is under it.

```rust
pub fn page_background(rgba: Option<[u8; 4]>, dark: bool, view: [u8; 3]) -> [u8; 3] {
    let under = if dark { DARK_CANVAS } else { view };
    let Some([r, g, b, a]) = rgba else { return under };
    let a = a as f64 / 255.0;
    let mix = |c: u8, u: u8| (c as f64 * a + u as f64 * (1.0 - a)).round() as u8;
    [mix(r, under[0]), mix(g, under[1]), mix(b, under[2])]
}
```

What main reads of the focused page's view for the bar: the address to
show (`ViewNavigator::shown`), whether it is loading, and whether back and
forward are possible. With no web page focused, it is the default:
nothing; for a focused terminal, main gives the folder its shell started
in (`folder`, shown as `folder_shown` writes it), which the bar shows only
for a terminal. For a focused Markdown page main gives the file's `file:`
address, and `markdown`. While the error page shows (`refused`), main gives the refused
address instead, with nothing loading, Back possible where something was
there before the error page, and, for a failed load's, Reload
(`can_reload`).

```rust
#[derive(Default)]
pub struct BarPage {
    pub url: String,
    pub folder: String,
    pub loading: bool,
    pub can_go_back: bool,
    pub can_go_forward: bool,
    pub refused: bool,
    pub can_reload: bool,
    pub markdown: bool,
    pub markdown_mode: Option<Mode>,
}
```

A terminal's folder is shown as shells show it (`folder_shown`): the home
folder as `~`, a folder inside it from `~/`, any other in full.

```rust
pub fn folder_shown(folder: &std::path::Path, home: Option<&std::path::Path>) -> String {
    match home.and_then(|h| folder.strip_prefix(h).ok()) {
        Some(rest) if rest.as_os_str().is_empty() => "~".to_string(),
        Some(rest) => format!("~/{}", rest.display()),
        None => folder.display().to_string(),
    }
}
```

`bar` and `pane` are the state the bar and the pane are sent. `bar` is the
bar's state, with the trust switch (`trusted`), or `None` when it is the
same as the last one sent, so it isn't sent again, unless main asks for
it whatever it is (`forced`). The address is split for display by
`display`. Two states are for when there is no address to show:

- `empty_page`: the focused page is the launcher (D118), as its kind says
  (`Page::is_launcher`), whatever the view reports: a launcher has no web
  view, and a web page with no address yet (one a page opened with
  `window.open()`) is not the launcher. It is set too with no row
  selected, since the empty view shows the launcher (D54). The bar then
  opens its address field, ready for typing, and main gives the bar the
  keyboard, so typing needs no click.
- `nothing_shown`: no row is selected, the empty view (D54). The bar then
  shows a hint instead of an address.

While the error page shows (`BarPage::refused`), the field holds the
refused address, whatever the page under it is: neither of these is set,
nor is `terminal`.

`pane` is the pane's state: every row, with its section, whether it is
selected, and its pages; every section, with its name, whether it is
collapsed and where it starts among the rows; the pane's notice; its tab,
and, on the Favorites tab, the favorites (`favorites_pane`). The
History tab's list is main's to add (`history_pane`, given the visits,
which main's history holds, and the clock), so it is none here. Each page has its title,
a detail line (the page's host; "Local file" for any `file:` page, whatever
its host, so that it doesn't read as a page with nothing loaded (D90);
"Empty" for any other page with no host; or "Terminal") and whether it
has a running view, which only main knows (`running`), and whether it is
the active viewer (`active`, the focused page). A launcher is
titled "New", the name of the button that opened it and of its page, and
its detail, the second line, where a web page shows its host, says what
kind of thing it is, "Launcher", as "Terminal" and "Local file" do (D90;
M5's Q17, as the Human ruled it). Both follow its kind, not its page's
title. A page main shows an error page for is sent the error page's
pill instead, whatever its kind: its title and detail (`set_error`,
below; "The pill over an error page").

`set_error` keeps the pill of a page main shows an error page for
(`error_pill`), or with none takes it off when the error page goes, and
says whether the pane's state changed, so main sends it only then. A
pill for a page the rows don't have is not kept: the empty view's error
page (the empty id) has none. While it is kept, the pane is sent it as
the page's title and detail; the page's own title and address are kept
as they were, so they are sent again once it is taken off. Main alone
takes a pill off, when its error page goes (`clear_refusal` in
`main.md`): a page closes by many paths, and every one ends in main's `apply`,
which drops each error page whose page has left the rows, and its pill
with it. Until then a closed page's pill is sent with no row, so the
pane never shows it.

```rust
impl Ui {
    pub fn set_error(&mut self, page: &str, pill: Option<ErrorPill>) -> bool {
        match pill.filter(|_| self.rows.page(page).is_some()) {
            Some(pill) => self.errors.insert(page.to_string(), pill.clone()).as_ref() != Some(&pill),
            None => self.errors.remove(page).is_some(),
        }
    }
}
```

```rust
impl Ui {
    pub fn bar(&mut self, page: BarPage, trusted: bool, forced: bool) -> Option<ChromeState> {
        let ours = !page.refused;
        let terminal = ours && self.rows.focused_page().is_some_and(|p| p.kind == Kind::Terminal);
        let nothing_shown = ours && self.rows.selected().is_none();
        let star = self.star_target().filter(|_| ours && !page.url.is_empty());
        let starrable = star.is_some();
        let state = ChromeState {
            starred: star.is_some_and(|(url, _)| self.favorites.contains(&url)),
            starrable,
            empty_page: ours && (nothing_shown || self.rows.focused_page().is_some_and(Page::is_launcher)),
            display: display(&page.url),
            url: page.url,
            loading: page.loading,
            can_go_back: page.can_go_back,
            can_go_forward: page.can_go_forward,
            bell: BellState { progress: self.downloads.progress(), ..self.notices.bell(self.right_open) },
            pane_open: self.pane_open(),
            terminal,
            folder: if terminal { page.folder } else { String::new() },
            nothing_shown,
            trusted,
            shield: shield_label(trusted, self.settings.trust != TrustLinks::default()),
            refused: page.refused,
            can_go_home: self.can_go_home(page.refused),
            can_reload: page.can_reload,
            menu_button: menu_button_state(SYSTEM),
            markdown: ours && page.markdown,
            markdown_mode: page.markdown_mode.filter(|_| ours && page.markdown),
        };
        if !forced && self.last_bar.as_ref() == Some(&state) {
            return None;
        }
        self.last_bar = Some(state.clone());
        Some(state)
    }

    pub fn pane(&self, running: impl Fn(&str) -> bool) -> PaneState {
        let active = self.rows.focused_page().map(|p| p.id.clone());
        let page = |p: &Page| {
            let (title, detail) = match self.errors.get(&p.id) {
                Some(error) => (error.title.clone(), error.detail.clone()),
                None => (pill_title(p), pill_detail(p)),
            };
            PanePage {
                id: p.id.clone(),
                title,
                detail,
                kind: p.kind,
                running: running(&p.id),
                active: active.as_deref() == Some(p.id.as_str()),
                can_add_favorite: self.can_add_page(p),
                tooltip: unloaded_address(p, running(&p.id)).unwrap_or_default().to_string(),
            }
        };
        let mut rows = Vec::new();
        let mut sections = Vec::new();
        for item in self.rows.items() {
            let section = match item {
                Item::Section(s) => {
                    sections.push(PaneSection { id: s.id.clone(), name: s.name.clone(), collapsed: s.collapsed, at: rows.len() });
                    s.id.as_str()
                }
                Item::Row(_) => "",
            };
            rows.extend(item.rows().iter().map(|r| {
                let lane = self.lane_pages(&r.pages);
                let lane_starred = lane.as_ref().is_some_and(|pages| {
                    self.favorites.contains_lane(&pages.iter().map(|(u, _)| u.clone()).collect::<Vec<_>>())
                });
                let can_add_favorite = if r.pages.len() == 1 {
                    self.can_add_page(&r.pages[0])
                } else {
                    lane.is_some() && !lane_starred
                };
                PaneRow {
                    id: r.id.clone(),
                    section: section.to_string(),
                    selected: Some(r.id.as_str()) == self.rows.selected(),
                    pages: r.pages.iter().map(page).collect(),
                    can_favorite_lane: lane.is_some(),
                    lane_starred,
                    can_add_favorite,
                }
            }));
        }
        let tab = self.rows.tab();
        let favorites = (tab == Tab::Favorites).then(|| self.favorites_pane());
        PaneState { rows, sections, notice: self.pane_notice.clone(), handled: self.pane_handled, ended: false, tab, history: None, favorites }
    }
}
```

A page's own title and the line under it, which its pill shows unless an
error page is over it, and its placeholder card always shows (`card`; a
page with an error page has that page in its place, never a card): a
launcher's title is "New", and the line is the page's kind or where it
is from, as `PanePage` says: for a web page, the host line `pill_detail`
names, running or not. Until a web page is running it has not been
loaded (D201), so its title is whatever was known without a visit: the
link text, or the history or favorite title (D218), and its pill's
tooltip is its full address (`unloaded_address`; the Human, 2026-12-04:
the second line is the site's name, as for any page, and the address
shows on hover). A new document's page (W5, `markdown::new_document`)
has "Markdown" for its line and no tooltip: its address is the run's
own, never shown. A page's source (`markdown::source_page`) has "Page
source", and no tooltip, for the same reason. A page's placeholder card has the same line.

```rust
fn pill_title(p: &Page) -> String {
    match p.kind {
        Kind::Launcher => "New".to_string(),
        Kind::Terminal | Kind::Page => p.title.clone(),
    }
}

fn unloaded_address(p: &Page, running: bool) -> Option<&str> {
    let shown = !p.url.is_empty() && !crate::viewer::markdown::made_this_run(&p.url);
    (!running && p.kind == Kind::Page && shown).then_some(p.url.as_str())
}

fn pill_detail(p: &Page) -> String {
    match p.kind {
        Kind::Terminal => "Terminal".to_string(),
        Kind::Launcher => "Launcher".to_string(),
        Kind::Page => match Url::parse(&p.url) {
            Ok(u) if u.scheme() == "file" => "Local file".to_string(),
            Ok(u) if u.scheme() == crate::viewer::markdown::NEW_DOCUMENT => "Markdown".to_string(),
            Ok(u) if u.scheme() == crate::viewer::markdown::SOURCE => "Page source".to_string(),
            Ok(u) => u.host_str().map_or_else(|| "Empty".to_string(), str::to_string),
            Err(_) => "Empty".to_string(),
        },
    }
}
```

`page_name` is how a notice names a page (`NoticeKind::PageNotOpened`):
its title as its pill has it, or, with none, its pill's line (its host,
"Local file", or its kind).

```rust
pub fn page_name(p: &Page) -> String {
    let title = pill_title(p);
    if title.is_empty() { pill_detail(p) } else { title }
}
```

`untitled_title` is the title a page whose document has none is given
(`main.md`, `title_read`): a local file's name, as browsers title a
plain-text or JSON file's tab by it (B3: such a page's pill read "Local
file"), made inert as the grid shows a file's name (`grid::inert`), so a
name's control and bidirectional characters show as their stand-ins and
an ordinary name is unchanged. Any other page gets none, and its pill
shows its detail line, its host.

```rust
pub fn untitled_title(url: &str) -> String {
    let name = Url::parse(url)
        .ok()
        .filter(|u| u.scheme() == "file")
        .and_then(|u| u.to_file_path().ok())
        .and_then(|p| p.file_name().map(|n| n.to_string_lossy().into_owned()));
    name.map_or_else(String::new, |n| bounded_title(&crate::grid::inert(&n)))
}
```

## Which viewer an answer is for

An answer that comes later than its question (the file picker's, for
Open File…, D290) is for the viewer that asked: `Asker` is the active
page's id (none for the empty view) and its view's generation, which
changes when the page is replaced in its place (a new document made
there, another kind of file opened). `answer_goes` is the one rule: the
answer goes only to the same page in the same view; any other is
dropped, and main says so (`main.md`, "Open File…").

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Asker {
    pub page: Option<String>,
    pub gen: Option<u64>,
}

pub fn answer_goes(asked: &Asker, now: &Asker) -> bool {
    asked == now
}
```

## The downloads list

The downloads list is this run's downloads, newest first, each as the
engine last reported it: where it is saved, how much has arrived of how
much, and whether it is running, finished, failed or cancelled (D101,
D104). The engine decides all of that; the list only keeps what it was
told, and is shown in the right pane's Downloads tab
(`assets/chrome/notices.html`; "The right pane"), which the bell at the
bar's right end, a button that never hides, opens. It is kept in memory only, so quitting clears it, and
nothing of it is saved (D50: no history).

The wrapper reports each download by a number it gives it, unique in the
run, as `DownloadEvent`s:

- `Started`: the engine has begun a download;
- `Saving`: it decided the file the download is saved to;
- `Asking`: the download's file isn't decided because macOS is asking
  the user about the folder it goes to: the item shows the name the site
  suggested, no path (none is its file yet, and none ever is if it ends
  so), and the folder it waits on (`waiting`), so the row says it waits
  rather than looking stalled; deciding the file (`Saving`) or the
  download's end ends the wait;
- `Progress`: how many bytes have arrived, and of how many, if the server
  said;
- `State`: it was paused or runs again (macOS), or it ended: finished,
  failed or cancelled;
- `Failed`: it ended failed for a reason the list says in words
  (`DownloadFailure`, below), which `State(Failed)` leaves unsaid.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum DownloadEvent {
    Started,
    Saving(std::path::PathBuf),
    Asking { name: String, folder: String },
    Progress { received: u64, total: Option<u64> },
    State(DownloadState),
    Failed(DownloadFailure),
}
```

A download that fails as it starts, because the engine can't make its
file, is failed with its reason (`DownloadFailure`), never paused: there
is nothing to resume, since nothing was written, and Resume would only
fail again the same way (B134). Each engine says so in its own error,
read by the wrapper and told apart here, so the tests can give each
engine's errors without the engine. The reason, "The file couldn't be
saved in the downloads folder.", is true of every error mapped to it,
at the start or later:

- WebKit on macOS (`from_webkit`): `NSURLErrorDomain`'s "cannot create
  file" (-3000) and "cannot open file" (-3001), from Foundation's
  `NSURLError.h`. -3000 is what macOS gave when it refused WebKit the
  Downloads folder (B134, seen on a Mac on 2026-12-24); WebKit gives
  resume data with it all the same, and the rule below keeps that from
  pausing it.
- WebKitGTK on Linux (`from_webkitgtk`): `WebKitDownloadError`'s
  destination error (`WEBKIT_DOWNLOAD_ERROR_DESTINATION`, 401), which it
  gives when it can't make the file (the `download-unwritable` scenario
  logs it), and also when a write fails part way (a full disk; found
  in review, not run here). WebKitGTK can't resume
  either (D101), so both are failed, with the reason.

On macOS only the two start errors are mapped: a write that fails part
way ("cannot write to file", -3003) is left as WebKit ends it, paused
with Resume where it gave resume data, since freeing space and resuming
can then work.

`ended_early` is the rule a download WebKit ended early follows, given
the folder macOS is still being asked about for it (`asking`, if its
file isn't decided yet: `wrapper/macos.md`, "The folder's permission"),
the failure its error maps to (if any) and whether WebKit gave resume
data. A download that ended while its folder was still being asked
about failed because of that wait, whatever WebKit's error (a Mac run
of 2026-12-24 saw a timeout, -1001, with no resume data), and nothing
was written: it fails as `Unanswered`, which says so and names the
folder, rather than with a bare Failed or a guess at the error. The
reason says the download ended, not that it timed out, since another
error could end it in that wait just the same. Otherwise a failure the
list says in words ends it failed, with the reason, even with resume
data; otherwise resume data pauses it (D128); otherwise it ends as the
engine reports. The macOS wrapper takes its answer before anything
pauses the download, so a start failure that arrives with resume data
is never paused.

macOS can also refuse Mako itself the folder: the Downloads, Desktop and
Documents folders, removable and network volumes, are its privacy
protection's (TCC), which asks the user before an app may use them, and
until then refuses with "Operation not permitted" (`EPERM`). Before a
download is handed to WebKit the wrapper looks in the folder it goes to
(`wrapper/macos.md`, "Downloads"), so that macOS asks for Mako, and a
refusal (`from_folder_check`) is `NotAllowed`, naming the folder by its
own name, never handed to WebKit; main then also says so in a notice
with the way to allow it (`DownloadNotAllowed`, under "The notices").
Any other error from that look (the folder unreadable to the account,
`EACCES`, or gone) isn't a refusal, and the download goes ahead, to fail
as the engine says if it must.

Every other error is not one of these, so the download ends as it did:
paused with Resume where WebKit can go on with it (a connection cut,
D128), failed with no reason otherwise. The reason names no path: the
list's line is narrow, and the file's path is the item's own.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum DownloadFailure {
    Unwritable,
    NotAllowed(String),
    Unanswered(String),
}

impl DownloadFailure {
    pub fn reason(&self) -> String {
        match self {
            DownloadFailure::Unwritable => "The file couldn't be saved in the downloads folder.".to_string(),
            DownloadFailure::NotAllowed(folder) => format!("Mako isn't allowed to save to {folder}."),
            DownloadFailure::Unanswered(folder) => {
                format!("The download ended while macOS was asking whether Mako may save to {folder}.")
            }
        }
    }

    pub fn from_folder_check(folder: &std::path::Path, error: &std::io::Error) -> Option<DownloadFailure> {
        const EPERM: i32 = 1;
        (error.raw_os_error() == Some(EPERM)).then(|| DownloadFailure::NotAllowed(DownloadFailure::folder_name(folder)))
    }

    pub fn folder_name(folder: &std::path::Path) -> String {
        folder.file_name().map_or_else(|| folder.display().to_string(), |n| n.to_string_lossy().into_owned())
    }

    pub fn from_webkit(domain: &str, code: i64) -> Option<DownloadFailure> {
        (domain == "NSURLErrorDomain" && matches!(code, -3000 | -3001)).then_some(DownloadFailure::Unwritable)
    }

    pub fn from_webkitgtk(domain: &str, code: i32) -> Option<DownloadFailure> {
        (domain == "WebKitDownloadError" && code == 401).then_some(DownloadFailure::Unwritable)
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum EndedEarly {
    Failed(DownloadFailure),
    Paused,
    AsReported,
}

pub fn ended_early(asking: Option<&str>, failure: Option<DownloadFailure>, resumable: bool) -> EndedEarly {
    match (asking, failure) {
        (Some(folder), _) => EndedEarly::Failed(DownloadFailure::Unanswered(folder.to_string())),
        (None, Some(failure)) => EndedEarly::Failed(failure),
        (None, None) if resumable => EndedEarly::Paused,
        (None, None) => EndedEarly::AsReported,
    }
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
decided it), its state, the bytes received, the bytes expected, `None`
when the server didn't say, and why it failed, in words, for a failure
the list can say (`DownloadFailure::reason`), `None` otherwise, and the
folder macOS is asking the user about for it (`waiting`, by its name),
while it waits on that, `None` otherwise: the row then says "Waiting for
macOS's permission to save to" the folder's name ("…to save to
Downloads…" for the Downloads folder) in place of its bytes. The
Downloads tab offers Pause only for a running download whose file is
decided (its path set): until then there is nothing to pause and resume
into (on macOS a download waits there while macOS asks the user about
its folder, `wrapper/macos.md`), so only Cancel applies, as D121's rule
greys a button that doesn't apply.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct DownloadItem {
    pub id: String,
    pub name: Option<String>,
    pub path: Option<String>,
    pub state: DownloadState,
    pub received: u64,
    pub total: Option<u64>,
    pub reason: Option<String>,
    pub waiting: Option<String>,
}
```

What the Downloads tab is sent: whether a download can be
paused and resumed here (`pause`), which the platform says, and the
items, newest first. A download can be cancelled on every platform, so
that isn't sent; nor is whether the pane is open, which is the
browser's to act on (main shows or hides the pane) and the bar's
button's to show.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct DownloadsState {
    pub pause: bool,
    pub items: Vec<DownloadItem>,
}
```

The list itself: its items, newest first.

```rust
#[derive(Debug, Default)]
pub struct DownloadList {
    items: Vec<DownloadItem>,
}
```

`apply` takes one of the wrapper's events for download `n`, and says
whether the list changed, so main tells the bar only then. A started
download goes first in the list; both wrappers take a fresh number for
every download, so a start is never for one already listed. Any other event
changes the listed download, through `change`: an event for a download the
list doesn't hold changes nothing, and so does any event after a download's
end, so an ended download stays as it ended. A path names the item by its last
part, as the file's name; a path without one (never given by the engine)
keeps the name unset. A name alone sets the name and leaves the path
unset. A failure with its reason ends it failed, with the reason.

```rust
impl DownloadList {
    pub fn apply(&mut self, n: u64, event: DownloadEvent) -> bool {
        let id = format!("d{n}");
        match event {
            DownloadEvent::Started => {
                let item = DownloadItem {
                    id,
                    name: None,
                    path: None,
                    state: DownloadState::Running,
                    received: 0,
                    total: None,
                    reason: None,
                    waiting: None,
                };
                self.items.insert(0, item);
                true
            }
            DownloadEvent::Saving(path) => self.change(&id, |item| {
                item.name = path.file_name().map(|n| n.to_string_lossy().into_owned());
                item.path = Some(path.to_string_lossy().into_owned());
                item.waiting = None;
            }),
            DownloadEvent::Asking { name, folder } => self.change(&id, |item| {
                item.name = Some(name);
                item.waiting = Some(folder);
            }),
            DownloadEvent::Progress { received, total } => self.change(&id, |item| {
                item.received = received;
                item.total = total;
            }),
            DownloadEvent::State(state) => self.change(&id, |item| {
                item.state = state;
                if state.ended() {
                    item.waiting = None;
                }
            }),
            DownloadEvent::Failed(failure) => self.change(&id, |item| {
                item.state = DownloadState::Failed;
                item.waiting = None;
                item.reason = Some(failure.reason());
            }),
        }
    }

    fn change(&mut self, id: &str, f: impl FnOnce(&mut DownloadItem)) -> bool {
        let Some(item) = self.items.iter_mut().find(|i| i.id == id && !i.state.ended()) else { return false };
        let before = item.clone();
        f(item);
        *item != before
    }
}
```

`state` is what the Downloads tab is sent, with whether the platform
can pause and resume a download.

`progress` is what the bell draws of the downloads (the Human,
2026-12-05: the one button shows a download's progress): `None` while
no download is going on (running or paused), so nothing is drawn;
otherwise how much has arrived of the downloads going on, in
thousandths, drawn as the Downloads tab draws one download's (a thin
track filled as the bytes arrive). The whole is the sum of the totals
the servers gave, and only those downloads count towards the part
arrived, so a download whose size is unknown neither fills nor empties
it; with no total known, it is 0, a track with nothing filled, which
still shows that something is downloading. Several downloads at once
show as one, as Safari's toolbar button shows them.

```rust
impl DownloadList {
    pub fn state(&self, pause: bool) -> DownloadsState {
        DownloadsState { pause, items: self.items.clone() }
    }

    pub fn progress(&self) -> Option<u32> {
        let going: Vec<&DownloadItem> =
            self.items.iter().filter(|i| matches!(i.state, DownloadState::Running | DownloadState::Paused)).collect();
        if going.is_empty() {
            return None;
        }
        let (got, whole) = going
            .iter()
            .filter_map(|i| i.total.filter(|&t| t > 0).map(|t| (i.received.min(t), t)))
            .fold((0u128, 0u128), |(g, w), (r, t)| (g + u128::from(r), w + u128::from(t)));
        Some((got * 1000).checked_div(whole).unwrap_or(0) as u32)
    }
}
```

A download's id in a message from the Downloads tab is `d` followed by 1 to 19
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

`download_number` reads a right pane message's download id as its number
(`download_id`); any other text makes the message fail to parse.

```rust
fn download_number<'de, D: serde::Deserializer<'de>>(de: D) -> Result<u64, D::Error> {
    let id = String::deserialize(de)?;
    download_id(&id).ok_or_else(|| serde::de::Error::custom("not a download id"))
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
four things the browser needs to know about a view:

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
Linux, when the engine reports that the load it belongs to failed. So the
mark is kept per navigation the user started, with its address when the
browser knows it (one typed, or a saved page's): a new navigation the user
starts while one is loading ends the first one in the engine, which reports
that load failed, and that failure must end only the first one's mark, not
the second's, whose commit would otherwise not be saved (found in M5's
T12). A failure ends the mark with its address, compared in the URL
parser's standard form; failing that, a mark with no known address (back,
forward and reload, whose address the engine chooses); failing that,
nothing, since it is then a load the user didn't start. A load the user
started that fails at another address, after a redirect, leaves its mark.
macOS reports no failure, so there a load that fails leaves its mark until
the next commit. Either way a mark left over only makes the next commit
save the navigator, as the user's action would have; a page's own commit
with no mark waits for the next save.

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

- **The address of the browser's own load** (`asked`): the address the
  browser last asked the view to load, from the user's navigation
  (`asked`, below), until that load commits, fails or is stopped. It is
  how a page swapped for a blank one is told (below).

- **A sign-in typed in the address** (`sign_in`, the passwords-in-addresses
  member looser): the name and password split from the address the user
  typed (`split_sign_in`), set as the user's navigation starts
  (`sign_in_typed`; every other user navigation sets none). It answers
  the first request for a sign-in from the origin it was typed for
  (`typed_sign_in`), once: that request takes it, answered or not. A
  request that comes after a failure (the server refused it) is never
  answered from it, so the sign-in box shows, as for a kept sign-in
  (`wrapper/mod.md`, "The kept sign-ins"). It also ends at the view's
  next commit, at the user's stop, and when the page's process ends, so
  it never outlives the load it was typed for, but for a load that
  failed, whose sign-in waits for the next commit or user navigation.

It also counts the view's commits (`navigation`): a navigation id, new
for every page the view commits, a reload or a return to the same
address included. Work started for the page showing and answered later
(a local page's link to a `.md` file, judged off the browser's thread,
`wrapper/mod.md`, `judge`) carries the id it was started under, and is
acted on only while the view's id is still that one, so a late answer
never acts on the page that replaced the one that asked. The address
alone wouldn't tell them apart: a page left and come back to has the
same address.

```rust
#[derive(Default)]
pub struct ViewNavigator {
    committed: Option<String>,
    user: Vec<Option<String>>,
    dropped: Option<String>,
    asked: Option<String>,
    commits: u64,
    sign_in: Option<TypedSignIn>,
}
```

When a load commits, its URL is the page showing, and every mark is used
up: a commit means the loads before it are over, whether or not the engine
reported them failed, and so is the browser's own load (`asked`). `commit` returns whether the commit is taken as the
user's: a mark was set, or this is the view's first commit. A page's own
navigation that commits while the user's is still pending is reported as
the user's too; the caller only saves the navigator for it, which is
harmless. `user_started` sets a mark, with the navigation's address if
known. `cancel` is the user's stop, which ends every load: it clears
every mark and the browser's own load. `failed` ends the mark of a load
that failed at `url`, as above, and the browser's own load whatever the
address: a failure after a redirect is reported at the redirected
address, and a page's own navigation that ends the browser's load
reports that load failed, so no failure leaves it standing. `ended` is
the page's web process ending, which ends its loads too. `committed`
gives the page showing, if any, and `navigation` its navigation id.

```rust
impl ViewNavigator {
    pub fn commit(&mut self, url: &str) -> bool {
        let first = self.committed.is_none();
        self.committed = Some(url.to_string());
        self.commits = self.commits.wrapping_add(1);
        let marked = !self.user.is_empty();
        self.user.clear();
        self.asked = None;
        self.sign_in = None;
        marked || first
    }

    pub fn user_started(&mut self, url: Option<&str>) {
        self.user.push(url.map(standard));
        self.dropped = None;
    }

    pub fn cancel(&mut self) {
        self.user.clear();
        self.asked = None;
        self.sign_in = None;
    }

    pub fn failed(&mut self, url: &str) {
        let url = Some(standard(url));
        let mark = self.user.iter().position(|m| *m == url).or_else(|| self.user.iter().position(Option::is_none));
        if let Some(i) = mark {
            self.user.remove(i);
        }
        self.asked = None;
    }

    pub fn ended(&mut self) {
        self.asked = None;
        self.sign_in = None;
    }

    pub fn committed(&self) -> Option<&str> {
        self.committed.as_deref()
    }

    pub fn navigation(&self) -> u64 {
        self.commits
    }

    pub fn sign_in_typed(&mut self, sign_in: Option<TypedSignIn>) {
        self.sign_in = sign_in;
    }

    pub fn typed_sign_in(&mut self, scheme: &str, host: &str, port: Option<u16>, retry: bool) -> Option<TypedSignIn> {
        if !self.sign_in.as_ref().is_some_and(|s| s.answers(scheme, host, port)) {
            return None;
        }
        self.sign_in.take().filter(|_| !retry)
    }
}
```

### A page swapped for a blank one

WebKit refuses some addresses without reporting a failure: a page on a
port the engine won't load from (`http://localhost:9/`, one of the Fetch
standard's bad ports) starts its load at that address, and then
`about:blank` commits in the page's place, with no failure reported,
on WebKitGTK 2.52.6 (the `refused-port` scenario) and, as the Human saw
it, on the Mac (2026-11-24). The page that was there is gone, replaced by
the blank one. So the swap is told from the engine's own events, with no
list of addresses of our own (the Human's ruling of 2026-11-24, as D122
follows the engine's list), for a load the browser itself asked for: the
browser asked the view to load a real address, not `about:blank` itself
(`asked`, from `main.md`'s `user_navigates`, the one place the user's
navigations in a view begin: an address typed or dropped, a launcher's
or a favorite's, a saved page opened, Reload on a failed load's error
page); no commit, failure, stop, end of the page's process, or refusal
by the engine's navigation hook came since (`refused`: the hook reports
no failure when it cancels a load); and what commits is `about:blank`
(`swapped_for`, asked before the
commit is recorded). Then the browser shows the failed load's error page
over the blank page (`wrapper/mod.md`, `record_page_load`).

A page's own navigations are never recorded, nor are Back, Forward and
the bar's Reload, whose address the engine chooses (`asked(None, ..)`,
which also ends a load of ours that one supersedes). So a page that
really goes to `about:blank` (a script, a link, a pop-up's
`window.open`, history) is no swap, and the decision is the same on both
systems, made from what the browser asked, not from what each engine
reports as a load starts (WebKitGTK 2.52.6 gives a page's own
navigation's start at the page's old address, T23).

Only a load that can end in a commit is recorded, since a load of ours
that ends with neither a commit nor a failure would leave the record
standing for a page's own `about:blank` later:

- **An address that isn't `http:` or `https:`** is not recorded: a
  saved `javascript:` address runs in the page and loads nothing, and a
  port the engine refuses is a web address's.
- **A same-document address** is not recorded: one that differs from
  the address the view shows (`showing`, the engine's) only by its
  fragment, and has one. WebKit only scrolls for it, with no commit and
  no failure (WebKitGTK, T23's probe, where the page then sending itself
  to `about:blank` showed a false error page; unchecked on a Mac). A refused port is
  never the page showing, so nothing is lost.
- **A 204 response and a download** need nothing here: WebKitGTK reports
  each load failed (102 of its policy errors, T23's probe), which ends
  the record; on macOS a navigation that became a download fails with
  102 too (`macos.md`, "What the engine says of a page's loads").

The record isn't ended at the engine's other changes of address, which
would be the general rule: WebKitGTK changes the view's address to the
one asked for as our load starts, before its commit, so that would end
every load of ours before its swap could be seen.

What this gives up, as T23's probe showed on WebKitGTK 2.52.6: a refused
port typed while the view is still loading anything (a load of ours, a
page's own navigation, or a committed page still loading what it holds)
shows the blank page as before, with no error page. The engine reports
the old load cancelled (302 of its network errors) after ours is asked
for and before `about:blank` commits, and any failure ends the record.
And a page's own link to a refused port: WebKitGTK refuses that inside
the page, which stays as it was, with nothing loaded, so there is no
swap to tell. A redirect from our address to a refused port is no swap
either: WebKitGTK reports it failed (103 of its policy errors, "Not
allowed to use restricted network port"), and the failed load's error
page shows, naming the address redirected to, with the engine's message
(T23's probe). `about:blank` is read by the URL parser: the `about`
scheme with the path `blank`, whatever query or fragment it has.

```rust
impl ViewNavigator {
    pub fn asked(&mut self, url: Option<&str>, showing: &str) {
        self.asked = url.filter(|u| loads(u) && !same_document(u, showing)).map(str::to_string);
    }

    pub fn swapped_for(&self, committed: &str) -> Option<String> {
        let asked = self.asked.as_deref().filter(|a| !a.is_empty() && !is_blank(a))?;
        is_blank(committed).then(|| asked.to_string())
    }

    pub fn refused(&mut self, url: &str) {
        if self.asked.as_deref().is_some_and(|a| standard(a) == standard(url)) {
            self.asked = None;
        }
    }
}

fn loads(url: &str) -> bool {
    Url::parse(url).is_ok_and(|u| matches!(u.scheme(), "http" | "https"))
}

fn same_document(url: &str, showing: &str) -> bool {
    let without = |u: &str| {
        Url::parse(u).ok().map(|mut u| {
            u.set_fragment(None);
            u
        })
    };
    Url::parse(url).is_ok_and(|u| u.fragment().is_some()) && without(url).is_some() && without(url) == without(showing)
}

fn is_blank(url: &str) -> bool {
    Url::parse(url).is_ok_and(|u| u.scheme() == "about" && u.path() == "blank")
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

The navigator is saved as `navigator.toml`, version 7 (M6, as the Human
ruled it on 2026-11-24: the rows, their sections and the window are kept
over a restart; every launch starts at the launcher, with nothing
selected and nothing loaded, D54; W4, as the Human ruled it on
2026-12-04: a lane made from a link stays checked over a restart; and W5,
E5, as the Human ruled it on 2026-12-05: a split's layout is kept over a
restart, each half with its mode). It holds:

- `version`, first;
- `pane`, whether the menu pane is open, left out while it is closed;
- `trusted`, whether the trust switch was on, left out while it is off
  (D227): absent means untrusted, so a file from before it and a first
  launch start untrusted;
- `tab`, which of the pane's tabs it shows (`Tab`, M6 T36), left out
  while it is Open;
- `[window]`, the window's frame (`x`, `y`, `width`, `height`, in logical
  pixels; "The window's frame", below), left out until one is known;
- one `[[item]]` table per item of the list, in order: a loose row,
  `kind = "row"`, or a section, `kind = "section"`. A row has its `id`
  and its pages, one to three, as one `[[item.page]]` table each, in order, the first on the
  left; a page is an `id`, a `title`, a `url` and a `kind` (`page`,
  `terminal` or `launcher`), and a web page zoomed away from the default
  has its `zoom`, the level (under "Zoom"), one made from a link to
  the file at its address its `link`, `markdown`, `page` or `file`
  (`LinkFrom`, under "Pages, rows and sections"), and a Markdown page in
  a mode other than Preview its `mode`, `edit`, `split-edit` or
  `split-preview` (`Mode`, there). A section has its `id`, its `name`, whether
  it is `collapsed`, and its rows, none or more, as one `[[item.row]]`
  table each, in order, shaped as a loose row is but for the `kind`, with
  their pages as `[[item.row.page]]` tables.

```toml
version = 7
pane = true
tab = "history"

[window]
x = 40
y = 30
width = 1200
height = 800

[[item]]
kind = "row"
id = "e2"

[[item.page]]
id = "e1"
title = "Docs"
url = "https://docs.example/"
kind = "page"
zoom = 1.25

[[item.page]]
id = "e3"
title = ""
url = ""
kind = "terminal"

[[item]]
kind = "section"
id = "e4"
name = "Work"
collapsed = false

[[item.row]]
id = "e6"

[[item.row.page]]
id = "e5"
title = "Notes"
url = "http://localhost:5173/"
kind = "page"

[[item.row.page]]
id = "e7"
title = "Plan"
url = "file:///home/me/notes/plan.md"
kind = "page"
link = "markdown"
```

So the file changes when the rows, the sections, a page's zoom or mark, the
pane, its tab, the window's frame or the trust switch do, and only then: after a relaunch the rows
are as they were at quit, none selected and none loaded, and the window
is where it was (the Human's ruling of 2026-11-24). The selection and
the focus aren't saved (D54: nothing records where the user was), nor is
a row's split (D39: kept until a restart, not over it); nor are the
openers and the pages Reopen closed row can bring back, which are runtime
state, nor what is open over the pages (the right pane, the find
bar, a dialog), nor whether the Settings window is open.

A version-5 file written before that ruling may hold `selected` and
`focused` at the top and `dividers` in a row: they are read and ignored,
whatever their values, so such a file opens at the launcher with every
split even, and the next save that writes anything writes it without
them. The version stayed 5: no reader takes a file without them for
anything but what it is, since each was optional.

A page's `mode` is version 7's one change from version 6, made the way
`link` was: a build before it would read a mode as a key it doesn't know
and set the file aside, so the version is new. A version-6 file is read
as version 7 with no modes: every Markdown page in it opens in Preview,
as it did when it was saved, and a `mode` in it, whatever its value, is
ignored. In a version-7 file a `mode` that isn't one of the three is no
mode (`lenient_mode`), and the rest of the file reads; a mode on a page
that isn't a Markdown page is dropped, and a split's half whose other
half isn't beside it is itself (`unsplit`).

A page's `link` is version 6's one change from version 5. A build before
it would read a mark as a key it doesn't know and set the file aside,
and one that read past it would open the lane unchecked; so the version
is new, and a build before it sets a version-6 file aside as a version
it doesn't know (D31). A version-5 file is read as version 6 with no
marks: every page in it was saved before a mark could be, and opens as
one the user named; a `link` in it, whatever its value, is ignored. In
a version-6 or version-7 file, a `link` that isn't `markdown`, `page` or `file`
(another word, a number, a list) can't be honoured as written, so it is read as
the safer choice: the page is checked as it opens, as a Markdown page's
link on a Markdown or table address and as a file link on any other
(`lenient_link`, `unknown_link`), and the rest of the file reads,
as a bad zoom or tab costs only itself. A mark on a page that isn't a
web page is dropped, as a zoom there is: it could never be checked.

`pane`, `tab`, `[window]`, `zoom`, `link` and `trusted` may each be left out: a file
without them reads with the pane closed on its Open tab, no frame,
every page at the default and unmarked, and the switch off. The tab came after version 5 was first
written, in the same unreleased milestone, so it stayed version 5, as
the pane and the frame did (M6 T3): a build before it refuses a file
holding it as a key it doesn't know (D31), and keeps the file aside. A
`tab` that isn't one of the three is the Open tab (`lenient_tab`), as a
`[window]` that isn't a frame is no frame: it is where the pane was
looking, not the user's work.

The versions before 5 are read and converted, and the next save that
writes anything writes version 7; a browser built before version 5
refuses a version-5 file as a format version it doesn't know, and keeps
it aside (D31). Each version before 5 gave each row a `folder`, a name or
empty, which was never shown as one: a row in a folder becomes a row of
the section of that name, the rows of one folder making one section, the
sections in the order their folders first appear, each where its first
row was; a row with an empty folder is a loose row. The new sections get
new ids. Old files hold no zoom, mark, pane or frame: every page is at the
default zoom and unmarked (a `zoom` or `link` an old file holds anyway, written by hand, is dropped), the
pane is closed and the window opens at its first size.

- Version 4 (D177) is version 5's rows as a flat list: one `[[row]]` table
  per row, with an `id`, a `folder` and its pages as `[[row.page]]`
  tables.
- Version 3 is version 2's shape with the launcher's own kind (UB-P1):
  each row a `left` page and an optional `right` one. Its `left` page is
  the row's first and its `right` page its second, kinds as written.
- Version 2 (D44) is the same shape, from before the launcher's kind: it
  held a launcher as a web page with no address, and is read as such
  (`old_launchers`, below).
- Version 1 (D31), from before M3, is read as one row per entry, the
  entry becoming the row's one page, with the entry's folder as the row's.
  Each converted row gets a fresh id.

Nothing writes versions 1 to 5 any more.

A file that can't be used is `Damaged`, with what is wrong; `NavigatorFile`,
below, keeps it aside (D31).

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Damaged(pub String);
```

The version written. Versions 1 to 6 are read too.

```rust
pub const FORMAT_VERSION: u32 = 7;
```

`Marks` are the pages made from a link: by page id, the address the
link gave and the kind of link (`LinkFrom`). Main holds them for the run
as `judged`, and the file holds them over a restart: no page holds its
own, so there is one place a mark is kept.

```rust
pub type Marks = std::collections::HashMap<String, (String, LinkFrom)>;
```

`to_toml_saved` writes version 7, version first: the pane, its tab and
the frame, and the items, without their splits, through the writing
types (`WriteItem` and the rest, under "The formats"), each web page
with its mark from `marks` while its address is the one noted: a page
that has gone elsewhere is written with none, as `judged` checks it only
at that address, and a page that isn't a web page never has one, since
it could never be checked; and each Markdown page with its mode from
`modes` while its address is the one the mode was set at, Preview
written as none. A new document's page (W5, `markdown::new_document`)
is left out, and so is a page's source (`markdown::source_page`;
`markdown::made_this_run` asks for both), and a row either leaves with
no page is too: its address is
the run's own and opens nothing after it, so it isn't restored (E5: its
edits are lost at quit), and no file holds such an address. `to_toml_marked` is the same with no modes, and
`to_toml` with no marks either. The data
is strings, numbers, booleans and enums, so the `expect` treats a
failure as a bug.

```rust
impl Navigator {
    pub fn to_toml(&self) -> String {
        self.to_toml_marked(&Marks::new())
    }

    pub fn to_toml_marked(&self, marks: &Marks) -> String {
        self.to_toml_saved(marks, &Modes::new())
    }

    pub fn to_toml_saved(&self, marks: &Marks, modes: &Modes) -> String {
        let items = self
            .items
            .iter()
            .filter_map(|item| match item {
                Item::Row(r) => WriteRow::of(r, marks, modes).map(WriteItem::Row),
                Item::Section(s) => Some(WriteItem::Section(WriteSection {
                    id: &s.id,
                    name: &s.name,
                    collapsed: s.collapsed,
                    rows: s.rows.iter().filter_map(|r| WriteRow::of(r, marks, modes)).collect(),
                })),
            })
            .collect();
        let file = File { version: FORMAT_VERSION, pane: self.pane, tab: self.tab, window: self.frame, trusted: self.trusted, items };
        toml::to_string(&file).expect("navigator serializes")
    }
}

impl<'a> WriteRow<'a> {
    fn of(r: &'a Row, marks: &Marks, modes: &Modes) -> Option<WriteRow<'a>> {
        let link = |p: &Page| marks.get(&p.id).filter(|(at, _)| *at == p.url && p.kind == Kind::Page).map(|&(_, l)| l);
        let mode = |p: &Page| Some(mode_of(modes, p)).filter(|&m| m != Mode::Preview && markdown_page(p));
        let page = |p: &'a Page| WritePage { id: &p.id, title: &p.title, url: &p.url, kind: p.kind, zoom: p.zoom, link: link(p), mode: mode(p) };
        let kept = |p: &&Page| !(p.kind == Kind::Page && crate::viewer::markdown::made_this_run(&p.url));
        let pages: Vec<WritePage> = r.pages.iter().filter(kept).map(page).collect();
        (!pages.is_empty()).then_some(WriteRow { id: &r.id, pages })
    }
}
```

The file is read through types of its own (`ReadItem`, `ReadRow`,
`ReadPage`, under "The formats"), which take one kind of page more than
the navigator holds: `settings`, the settings page once shown in a row
(D188), which no build wrote but a hand-written file may hold. The
settings are a window of their own now (D198), so every reader leaves
such a page out (`ReadRow::row`, which is `without_settings` for one
row), with a loose row it leaves empty; a section's row it leaves empty
goes from the section, and the section stays. A row read with no pages at
all isn't one it left empty, so it stays, for `check_rows` to refuse. So the
file reads as if the page weren't there, rather than being damaged, and
the next save that writes anything writes it without the page. It is
dropped, not made a launcher in its place: a launcher would be a row the
user never made.

```rust
fn without_settings(items: Vec<ReadItem>) -> Vec<Item> {
    items
        .into_iter()
        .filter_map(|item| match item {
            ReadItem::Row(r) => r.row().map(Item::Row),
            ReadItem::Section(s) => Some(Item::Section(Section {
                id: s.id,
                name: s.name,
                collapsed: s.collapsed,
                rows: s.rows.into_iter().filter_map(ReadRow::row).collect(),
            })),
        })
        .collect()
}
```

`read_toml_saved` reads the version first, ignoring the rest, to choose the
format, and refuses any version it doesn't know. It gives the navigator,
the marks and the modes the file holds; `read_toml` is the navigator and
the marks, and `from_toml` the navigator alone.

A version-7, -6 or -5 file (`from_items_file`) is read as written, without a page
of the old kind `settings` (`without_settings`). Every id must be one `valid_id` accepts, and every row
must hold one to three pages (`check_rows`), or the file is damaged. What
can be put right is, rather than the file refused: an id that repeats one
before it, of a page, a row or a section, gets a new id (`renew_ids`); a
section's name is bounded; a
zoom on a page that isn't a web page, or one outside the zoom's levels
(`good_zoom`), is dropped, and so is a mark on a page that isn't a web
page, or any mark in a version-5 file (`marks_of`); a `[window]` that isn't a frame (a key
missing or unknown, a number of the wrong kind, a size below zero) is no
frame (`lenient_frame`), and a tab that isn't one is the Open tab
(`lenient_tab`). The navigator then has the file's pane, its tab and its
frame and its switch, as given, and nothing selected, as a new one (D54): main puts the
frame on a screen as it opens the window (`on_screen`), and shows the
launcher.

An older file (`from_old`) is read into rows with their folders
(`converted`, `version_4`, `version_1`), without such a page, and
checked as before: every id must be valid and used once (`check_ids`),
and every row hold one to three pages. A version-1 file has its page ids
checked only, since its rows have none. A version-1 or version-2 file's
rows have an old launcher read as the launcher (`old_launchers`); a
version-3 or version-4 file's are read as written. Then the folders
become sections (`sectioned`), and the sections and version 1's rows get
their ids (`renew_ids`), after `from_items` has counted the ids read, so
no new id is one of them.

Either way, `continues` checks last that the navigator can make new ids,
so the new ids given on reading count too.

```rust
impl Navigator {
    pub fn from_toml(text: &str) -> Result<Navigator, Damaged> {
        Navigator::read_toml(text).map(|(n, _)| n)
    }

    pub fn read_toml(text: &str) -> Result<(Navigator, Marks), Damaged> {
        Navigator::read_toml_saved(text).map(|(n, marks, _)| (n, marks))
    }

    pub fn read_toml_saved(text: &str) -> Result<(Navigator, Marks, Modes), Damaged> {
        let unmarked = |n: Result<Navigator, Damaged>| n.map(|n| (n, Marks::new(), Modes::new()));
        match toml::from_str::<Version>(text).map_err(damaged)?.version {
            1 => unmarked(Navigator::from_old(version_1(text)?, true, false)),
            2 => unmarked(Navigator::from_old(converted(text)?, true, true)),
            3 => unmarked(Navigator::from_old(converted(text)?, false, true)),
            4 => unmarked(Navigator::from_old(version_4(text)?, false, true)),
            5 => Navigator::from_items_file(text, false, false),
            6 => Navigator::from_items_file(text, true, false),
            FORMAT_VERSION => Navigator::from_items_file(text, true, true),
            v => Err(Damaged(format!("unknown format version {v}"))),
        }
    }

    fn from_items_file(text: &str, marked: bool, moded: bool) -> Result<(Navigator, Marks, Modes), Damaged> {
        let file: FileRead = toml::from_str(text).map_err(damaged)?;
        let links = if marked { read_links(&file.items) } else { Vec::new() };
        let read_modes = if moded { read_page_modes(&file.items) } else { Vec::new() };
        let items = without_settings(file.items);
        if let Some(id) = items.iter().flat_map(Item::ids).find(|id| !valid_id(id)) {
            return Err(Damaged(format!("bad id {id:?}")));
        }
        check_rows(items.iter().flat_map(Item::rows))?;
        let mut n = Navigator::from_items(items);
        n.renew_ids();
        for item in &mut n.items {
            if let Item::Section(s) = item {
                s.name = bounded_name(&s.name);
            }
        }
        for p in n.all_mut().flat_map(|r| &mut r.pages).filter(|p| !good_zoom(p)) {
            p.zoom = None;
        }
        n.pane = file.pane;
        n.tab = file.tab;
        n.frame = file.window;
        n.trusted = file.trusted;
        let marks = marks_of(&n, links);
        let mut modes = modes_of(&n, read_modes);
        n.unsplit(&mut modes);
        Ok((continues(n)?, marks, modes))
    }

    fn from_old(rows: Vec<(String, ReadRow)>, launchers: bool, row_ids: bool) -> Result<Navigator, Damaged> {
        let mut rows: Vec<(String, Row)> = rows.into_iter().filter_map(|(f, r)| Some((f, r.row()?))).collect();
        if row_ids {
            check_ids(rows.iter().flat_map(|(_, r)| r.ids()))?;
        } else {
            check_ids(rows.iter().flat_map(|(_, r)| r.pages.iter().map(|p| &p.id)))?;
        }
        check_rows(rows.iter().map(|(_, r)| r))?;
        if launchers {
            for (_, r) in &mut rows {
                old_launchers(r);
            }
        }
        for p in rows.iter_mut().flat_map(|(_, r)| &mut r.pages) {
            p.zoom = None;
        }
        let mut n = Navigator::from_items(sectioned(rows));
        n.renew_ids();
        continues(n)
    }
}
```

`read_links` is each page's mark as read, in the order the navigator
will hold the pages: every page but one of the kind `settings`, which
`without_settings` leaves out, each row's in order, the rows in the
list's order. `marks_of` pairs them with the pages read, after their
ids are renewed, so a page whose repeated id was renewed keeps its own
mark under its new id; a page that isn't a web page has none.

```rust
fn read_links(items: &[ReadItem]) -> Vec<Option<ReadLink>> {
    let rows = items.iter().flat_map(|item| match item {
        ReadItem::Row(r) => std::slice::from_ref(r),
        ReadItem::Section(s) => s.rows.as_slice(),
    });
    rows.flat_map(|r| &r.pages).filter(|p| !matches!(p.kind, ReadKind::Settings)).map(|p| p.link).collect()
}

fn read_page_modes(items: &[ReadItem]) -> Vec<Option<Mode>> {
    let rows = items.iter().flat_map(|item| match item {
        ReadItem::Row(r) => std::slice::from_ref(r),
        ReadItem::Section(s) => s.rows.as_slice(),
    });
    rows.flat_map(|r| &r.pages).filter(|p| !matches!(p.kind, ReadKind::Settings)).map(|p| p.mode).collect()
}

fn modes_of(n: &Navigator, read: Vec<Option<Mode>>) -> Modes {
    let pages = n.all().flat_map(|r| &r.pages);
    pages
        .zip(read)
        .filter(|(p, _)| markdown_page(p))
        .filter_map(|(p, mode)| Some((p.id.clone(), (p.url.clone(), mode.filter(|&m| m != Mode::Preview)?))))
        .collect()
}

fn markdown_page(p: &Page) -> bool {
    p.kind == Kind::Page && crate::viewer::markdown::is_markdown(&p.url)
}

fn marks_of(n: &Navigator, links: Vec<Option<ReadLink>>) -> Marks {
    let pages = n.all().flat_map(|r| &r.pages);
    pages
        .zip(links)
        .filter(|(p, _)| p.kind == Kind::Page)
        .filter_map(|(p, link)| {
            let from = match link? {
                ReadLink::Known(from) => from,
                ReadLink::Unknown => unknown_link(&p.url),
            };
            Some((p.id.clone(), (p.url.clone(), from)))
        })
        .collect()
}
```

### The window's frame

The window's frame is where it is on the screens and how big it is: its
top-left corner, decorations included, as tao's outer position gives it,
and its inner size, both in logical pixels, as the layout is. Main reads
it as it saves (`set_frame`) and opens the window with it at launch; a
window full screen, maximized or minimized isn't read, so the frame kept
is the last one the user gave it.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Frame {
    pub x: i32,
    pub y: i32,
    pub width: u32,
    pub height: u32,
}
```

A saved frame may lie where no screen is now: a screen unplugged, or a
smaller one. `on_screen` puts it on one of the screens given, the first
being the primary, each a frame in the same coordinates: the screen it
overlaps most, or the primary if it overlaps none; there it is made no
larger than the screen and moved, as little as it takes, to lie inside
it, as browsers bring a window back onto a screen. With no screens known
it is left as it is. The window's own minimum size still applies over
this (`MIN_WIDTH`, `MIN_HEIGHT`). The corner is the outer one and the
size the inner, so a window just inside a screen's bottom or right edge
can still have its decorations' few pixels past it; that is unchecked on
a screen with decorations (the tests' display has none).

```rust
pub fn on_screen(frame: Frame, screens: &[Frame]) -> Frame {
    let span = |a: i32, al: u32, b: i32, bl: u32| (i64::from(a) + i64::from(al)).min(i64::from(b) + i64::from(bl)) - i64::from(a).max(i64::from(b));
    let overlap = |s: &Frame| span(frame.x, frame.width, s.x, s.width).max(0) * span(frame.y, frame.height, s.y, s.height).max(0);
    let Some(first) = screens.first() else { return frame };
    let best = screens.iter().max_by_key(|s| overlap(s)).filter(|s| overlap(s) > 0).unwrap_or(first);
    let width = frame.width.min(best.width);
    let height = frame.height.min(best.height);
    let inside = |at: i32, len: u32, start: i32, room: u32| {
        let last = i64::from(start) + i64::from(room) - i64::from(len);
        i64::from(at).clamp(i64::from(start), last) as i32
    };
    Frame { x: inside(frame.x, width, best.x, best.width), y: inside(frame.y, height, best.y, best.height), width, height }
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

A version-7, -6 or -5 file is the version, the pane, its tab, the window's frame, the
trust switch, and the
items, each written as an `[[item]]` table, with its rows and pages,
each page with its mark and mode (`File`, `WriteItem`, `WriteSection`,
`WriteRow`, `WritePage`, borrowing the navigator's items and taking the
marks beside them); read, it is the same tables (`FileRead`, `ReadItem`,
`ReadSection`, `ReadRow`, `ReadPage`), but that a page's kind may also
be `settings` (`ReadKind`), which `without_settings` leaves out, that a
page's `link` and `mode` are read leniently (`lenient_link`, `lenient_mode`), and that the keys no
longer written, `selected` and `focused` at the top and `dividers` in a
row, are taken as any value and ignored (`serde::de::IgnoredAny`). Other
unknown keys are refused, at the top and in an item, a section, a row or
a page.

```rust
#[derive(Serialize)]
struct File<'a> {
    version: u32,
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pane: bool,
    #[serde(skip_serializing_if = "Tab::is_open")]
    tab: Tab,
    #[serde(skip_serializing_if = "Option::is_none")]
    window: Option<Frame>,
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    trusted: bool,
    #[serde(rename = "item")]
    items: Vec<WriteItem<'a>>,
}

#[derive(Serialize)]
#[serde(tag = "kind", rename_all = "lowercase")]
enum WriteItem<'a> {
    Row(WriteRow<'a>),
    Section(WriteSection<'a>),
}

#[derive(Serialize)]
struct WriteSection<'a> {
    id: &'a str,
    name: &'a str,
    collapsed: bool,
    #[serde(rename = "row")]
    rows: Vec<WriteRow<'a>>,
}

#[derive(Serialize)]
struct WriteRow<'a> {
    id: &'a str,
    #[serde(rename = "page")]
    pages: Vec<WritePage<'a>>,
}

#[derive(Serialize)]
struct WritePage<'a> {
    id: &'a str,
    title: &'a str,
    url: &'a str,
    kind: Kind,
    #[serde(skip_serializing_if = "Option::is_none")]
    zoom: Option<f64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    link: Option<LinkFrom>,
    #[serde(skip_serializing_if = "Option::is_none")]
    mode: Option<Mode>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct FileRead {
    #[serde(rename = "version")]
    _version: u32,
    #[serde(default, rename = "selected")]
    _selected: serde::de::IgnoredAny,
    #[serde(default, rename = "focused")]
    _focused: serde::de::IgnoredAny,
    #[serde(default)]
    pane: bool,
    #[serde(default, deserialize_with = "lenient_tab")]
    tab: Tab,
    #[serde(default, deserialize_with = "lenient_frame")]
    window: Option<Frame>,
    #[serde(default)]
    trusted: bool,
    #[serde(default, rename = "item")]
    items: Vec<ReadItem>,
}

#[derive(Deserialize)]
#[serde(tag = "kind", rename_all = "lowercase")]
enum ReadItem {
    Row(ReadRow),
    Section(ReadSection),
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ReadSection {
    id: String,
    name: String,
    #[serde(default)]
    collapsed: bool,
    #[serde(default, rename = "row")]
    rows: Vec<ReadRow>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ReadRow {
    id: String,
    #[serde(default, rename = "dividers")]
    _dividers: serde::de::IgnoredAny,
    #[serde(rename = "page")]
    pages: Vec<ReadPage>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ReadPage {
    id: String,
    title: String,
    url: String,
    kind: ReadKind,
    #[serde(default)]
    zoom: Option<f64>,
    #[serde(default, deserialize_with = "lenient_link")]
    link: Option<ReadLink>,
    #[serde(default, deserialize_with = "lenient_mode")]
    mode: Option<Mode>,
}

#[derive(Deserialize)]
#[serde(rename_all = "lowercase")]
enum ReadKind {
    Page,
    Terminal,
    Launcher,
    Settings,
}
```

`ReadPage::page` is the page, or none for the kind `settings`;
`ReadRow::row` is the row without such pages (`without_settings`, above),
evenly split; `ReadRow::new` is a row read from an older version, which
had no splits.

```rust
impl ReadPage {
    fn page(self) -> Option<Page> {
        let kind = match self.kind {
            ReadKind::Page => Kind::Page,
            ReadKind::Terminal => Kind::Terminal,
            ReadKind::Launcher => Kind::Launcher,
            ReadKind::Settings => return None,
        };
        Some(Page { id: self.id, title: self.title, url: self.url, kind, zoom: self.zoom })
    }
}

impl ReadRow {
    fn new(id: String, pages: Vec<ReadPage>) -> ReadRow {
        ReadRow { id, _dividers: serde::de::IgnoredAny, pages }
    }

    fn row(self) -> Option<Row> {
        let read = self.pages.len();
        let pages: Vec<Page> = self.pages.into_iter().filter_map(ReadPage::page).collect();
        (pages.len() == read || !pages.is_empty()).then_some(Row { id: self.id, dividers: Vec::new(), pages })
    }
}
```

`lenient_frame` reads `[window]` as any TOML value and keeps it only if
it is a frame (`Frame`, whose unknown keys are refused as everywhere
else), so a frame that can't be used costs the window its place, not the
file: the window then opens as it does with none.

```rust
fn lenient_frame<'de, D: serde::Deserializer<'de>>(d: D) -> Result<Option<Frame>, D::Error> {
    let value = toml::Value::deserialize(d)?;
    Ok(Frame::deserialize(value).ok())
}
```

`lenient_tab` reads `tab` the same way: as any TOML value, kept only if
it names one of the pane's tabs, and otherwise the Open tab.

```rust
fn lenient_tab<'de, D: serde::Deserializer<'de>>(d: D) -> Result<Tab, D::Error> {
    let value = toml::Value::deserialize(d)?;
    Ok(Tab::deserialize(value).unwrap_or_default())
}
```

`lenient_link` reads a page's `link` the same way, as any TOML value,
but what it can't read is the safer choice, not none: a page with a
`link` was made from a link, so a value that isn't `markdown`, `page`
or `file` is still a mark (`ReadLink::Unknown`), which `marks_of` makes
the mark that is checked as the page opens, by its address
(`unknown_link`): a Markdown page's link (`LinkFrom::Markdown`) for a
Markdown or table file, which their viewers check, and a file link
(`LinkFrom::File`) for any other address, which main checks as a web
page's lane loads (`main.md`, `open_page`, which checks any mark at its
address). A version-5 or older file's `link`, read here too, is then
dropped whatever it held (`read_toml`), so it never damages one.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum ReadLink {
    Known(LinkFrom),
    Unknown,
}

fn lenient_link<'de, D: serde::Deserializer<'de>>(d: D) -> Result<Option<ReadLink>, D::Error> {
    let value = toml::Value::deserialize(d)?;
    Ok(Some(LinkFrom::deserialize(value).map_or(ReadLink::Unknown, ReadLink::Known)))
}

fn unknown_link(url: &str) -> LinkFrom {
    if crate::viewer::markdown::is_markdown(url) || crate::grid::is_table(url) { LinkFrom::Markdown } else { LinkFrom::File }
}
```

`lenient_mode` reads a page's `mode` the same way, and what it can't read
is no mode: the page opens as a preview, as every Markdown page did
before W5, which reads its file and nothing else; a split's other half
is then alone, and `unsplit` makes it itself. A version-6 or older file's
`mode` is dropped whatever it held.

```rust
fn lenient_mode<'de, D: serde::Deserializer<'de>>(d: D) -> Result<Option<Mode>, D::Error> {
    let value = toml::Value::deserialize(d)?;
    Ok(Mode::deserialize(value).ok())
}
```

A version-4 file is the version and the rows, each a `[[row]]` table with
its id, its folder and its pages as `[[row.page]]` tables. Unknown keys
are refused here too, a version-5 row's dividers among them. The version
is already known when this is read, so its field is not kept.
`version_4` reads one into rows with their folders.

```rust
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct File4 {
    #[serde(rename = "version")]
    _version: u32,
    #[serde(default, rename = "row")]
    rows: Vec<Row4>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Row4 {
    id: String,
    folder: String,
    #[serde(rename = "page")]
    pages: Vec<ReadPage>,
}

fn version_4(text: &str) -> Result<Vec<(String, ReadRow)>, Damaged> {
    let file: File4 = toml::from_str(text).map_err(damaged)?;
    Ok(file.rows.into_iter().map(|r| (r.folder, ReadRow::new(r.id, r.pages))).collect())
}
```

A version-2 or version-3 file is the version and the rows in the shape
before rows of three: each `[[row]]` table holds a `left` page and an
optional `right` one. Unknown keys are refused here too, a version-4
row's `page` list among them. The two versions differ only in how a
launcher is held (`old_launchers`). The version is already known when this
is read, so its field is not kept.

```rust
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct PairsFile {
    #[serde(rename = "version")]
    _version: u32,
    #[serde(default, rename = "row")]
    rows: Vec<PairRow>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct PairRow {
    id: String,
    folder: String,
    left: ReadPage,
    right: Option<ReadPage>,
}
```

`converted` reads such a file into rows with their folders: the `left`
page first, then the `right` page if there is one.

```rust
fn converted(text: &str) -> Result<Vec<(String, ReadRow)>, Damaged> {
    let file: PairsFile = toml::from_str(text).map_err(damaged)?;
    let row = |r: PairRow| (r.folder, ReadRow::new(r.id, std::iter::once(r.left).chain(r.right).collect()));
    Ok(file.rows.into_iter().map(row).collect())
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
folder may be left out, and are then empty. A `link` written into one by
hand is ignored, whatever it holds, as an older file's is. `version_1` reads a file into
rows of one page each, with the entry's folder, and with no id yet.

```rust
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Entry {
    id: String,
    title: String,
    #[serde(default)]
    url: String,
    kind: ReadKind,
    #[serde(default)]
    folder: String,
    #[serde(default, rename = "link")]
    _link: serde::de::IgnoredAny,
}

fn version_1(text: &str) -> Result<Vec<(String, ReadRow)>, Damaged> {
    let file: Version1 = toml::from_str(text).map_err(damaged)?;
    let page = |e: Entry| ReadPage { id: e.id, title: e.title, url: e.url, kind: e.kind, zoom: None, link: None, mode: None };
    let row = |e: Entry| (e.folder.clone(), ReadRow::new(String::new(), vec![page(e)]));
    Ok(file.entries.into_iter().map(row).collect())
}
```

### Checks beyond the format

A TOML error becomes `Damaged` with the parser's message as the reason.

```rust
fn damaged(e: toml::de::Error) -> Damaged {
    Damaged(e.message().to_string())
}
```

In an older file, besides what serde checks, every id read must be one
`valid_id` accepts and used once, since every operation finds rows and
pages by id (a version-5 or version-6 file has its repeated ids renewed instead).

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

`renew_ids` gives a new id to every id that is empty (a section made from
a folder, a version-1 row) or repeats one before it in the list's order, a
section's own id first, then each of its rows' ids, a row's own first,
then its pages'. The first holder of an id keeps it. The new ids come from the counter, above
every id read, so none repeats one.

```rust
impl Navigator {
    fn renew_ids(&mut self) {
        let ids = self.next.clone();
        let mut seen = std::collections::HashSet::new();
        let mut renew = |id: &mut String| renew_blank_or_seen(id, &mut seen, &ids);
        for item in &mut self.items {
            if let Item::Section(s) = item {
                renew(&mut s.id);
            }
            for r in item.rows_mut() {
                renew(&mut r.id);
                for p in &mut r.pages {
                    renew(&mut p.id);
                }
            }
        }
    }
}
```

A page's zoom read from a file is used when the operations could have
made it: on a web page, and a finite level between the least and the
most of the zoom's levels (`ZOOM_LEVELS`). A page with none is at the
default.

```rust
fn good_zoom(p: &Page) -> bool {
    let (least, most) = (ZOOM_LEVELS[0], ZOOM_LEVELS[ZOOM_LEVELS.len() - 1]);
    p.zoom.is_none_or(|z| p.kind == Kind::Page && (least..=most).contains(&z))
}
```

The number of the last id `valid_id` accepts: nine digits.

```rust
const LAST_ID: u64 = 999_999_999;
```

Every row read holds one to `MAX_PAGES` pages (D177), as every row the
operations make does: the file's list of pages could hold none or more, and
such a row is refused, with the file, as damaged.

```rust
fn check_rows<'a>(mut rows: impl Iterator<Item = &'a Row>) -> Result<(), Damaged> {
    match rows.find(|r| !(1..=MAX_PAGES).contains(&r.pages.len())) {
        Some(r) => Err(Damaged(format!("lane {:?} holds {} pages, not 1 to {MAX_PAGES}", r.id, r.pages.len()))),
        None => Ok(()),
    }
}
```

A navigator must be able to go on from what it read: a new row takes two
ids, its page's and its own, and both must be ones `valid_id` accepts, or
the saved file would not read again (B12). `continues` refuses a navigator
whose next two ids would not both be valid: one holding `e999999998` or
`e999999999`, or a file whose new ids on reading take them. Such a file
is damaged, like any other the browser can't use (D31).

```rust
fn continues(n: Navigator) -> Result<Navigator, Damaged> {
    let next = n.next.0.get();
    if next + 1 > LAST_ID {
        return Err(Damaged(format!("id e{} leaves no room for new ids", next - 1)));
    }
    Ok(n)
}
```

`old_launchers` reads a launcher written before the launcher had a kind of
its own (see "Pages, rows and sections"): in a version-1 or version-2
file, a web page with no address, anywhere in a row, is read as the
launcher, so a file written then keeps its launchers, and the next save
that writes anything writes them with their kind. It is never applied
from version 3 on, where a web page with no address is one a page opened
with none (`window.open()`), saved before its first commit (main saves
when its row is made), and stays a web page.

```rust
fn old_launchers(r: &mut Row) {
    for p in &mut r.pages {
        if p.kind == Kind::Page && p.url.is_empty() {
            p.kind = Kind::Launcher;
        }
    }
}
```

`sectioned` makes an older file's rows into the list: a row whose folder,
bounded as a section's name is, is empty is a loose row, in its place;
the first row of a folder makes a section of that name in its place, with
no id yet, and each later row of the folder joins that section, in order.

```rust
fn sectioned(rows: Vec<(String, Row)>) -> Vec<Item> {
    let mut items: Vec<Item> = Vec::new();
    for (folder, row) in rows {
        let name = bounded_name(&folder);
        if name.is_empty() {
            items.push(Item::Row(row));
            continue;
        }
        let section = items.iter_mut().find_map(|i| match i {
            Item::Section(s) if s.name == name => Some(s),
            _ => None,
        });
        match section {
            Some(s) => s.rows.push(row),
            None => items.push(Item::Section(Section { id: String::new(), name, collapsed: false, rows: vec![row] })),
        }
    }
    items
}
```

### Reading and saving the file

`NavigatorFile` is the file on disk, `navigator.toml` in the data folder
main names. The library has no test log, so what happened is returned, and
main logs it. It holds the folder, or `None` when saving is off for this
run (a damaged file that couldn't be moved aside, so it is never written
over); `saved`, the text as the file last held it, read at launch or
written since, so an unchanged file is never rewritten; and whether a
failed save has been reported yet.

```rust
use std::path::{Path, PathBuf};

pub struct NavigatorFile {
    dir: Option<PathBuf>,
    saved: Option<String>,
    failure_reported: bool,
}
```

```rust
const NAVIGATOR_FILE: &str = "navigator.toml";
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

`read` reads the navigator from `navigator.toml` (`read_toml_saved`, which also
reads versions 1 to 6). A file of an older version is read, not rewritten:
the text kept as saved is the navigator as version 7 writes it, so the
file is written, in version 7, at the first save after what it holds
changes. It gives the marks and the modes the file holds too, which main
takes as its `judged` and its `modes`. No file is an empty navigator, and nothing saved yet. A
file that can't be read, or can't be parsed, is damaged, and `set_aside`
keeps it aside, not lost (D31): it is renamed with a timestamp, the
navigator starts empty, and the pane says so. If it can't even be moved
aside, saving is off, so the file is never written over.

```rust
impl NavigatorFile {
    pub fn read(dir: &Path) -> (NavigatorFile, Navigator, Marks, Modes, Option<SetAside>) {
        let file = |saved, saving: bool| NavigatorFile { dir: saving.then(|| dir.to_path_buf()), saved, failure_reported: false };
        let why = match std::fs::read_to_string(dir.join(NAVIGATOR_FILE)).map(|text| Navigator::read_toml_saved(&text)) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                return (file(None, true), Navigator::new(), Marks::new(), Modes::new(), None);
            }
            Err(e) => e.to_string(),
            Ok(Err(damaged)) => damaged.0,
            Ok(Ok((rows, marks, modes))) => {
                return (file(Some(rows.to_toml_saved(&marks, &modes)), true), rows, marks, modes, None);
            }
        };
        let aside = set_aside(dir, &why);
        (file(None, aside.saving), Navigator::new(), Marks::new(), Modes::new(), Some(aside))
    }
}
```

`set_aside` renames a damaged file `navigator.toml.damaged-<stamp>`, and
gives the notice for it: that it couldn't be read and why, where it was
kept, and that the navigator starts empty. When the rename fails, saving
goes off, and the notice says that it couldn't be moved aside either.

```rust
fn set_aside(dir: &Path, why: &str) -> SetAside {
    let stamp = Clock::unix_nanos();
    let kept_name = format!("{NAVIGATOR_FILE}.damaged-{stamp}");
    let kept = dir.join(&kept_name);
    let (notice, saving) = match std::fs::rename(dir.join(NAVIGATOR_FILE), &kept) {
        Ok(()) => (
            format!("Your saved navigator couldn't be read ({why}). The file was kept as {kept_name}, and the navigator starts empty."),
            true,
        ),
        Err(e) => (
            format!(
                "Your saved navigator couldn't be read ({why}) or moved aside ({e}): \
                 the navigator starts empty, and changes won't be saved until the browser restarts."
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

`save` writes the navigator, with main's marks and modes (`to_toml_saved`), only
when what the file holds changed: its text is compared with `saved`. A write that fails leaves the change unsaved in memory, and
the next save tries again.

```rust
impl NavigatorFile {
    pub fn save(&mut self, rows: &Navigator, marks: &Marks, modes: &Modes) -> Saved {
        let text = rows.to_toml_saved(marks, modes);
        let Some(dir) = &self.dir else { return Saved::Unchanged };
        if self.saved.as_ref() == Some(&text) {
            return Saved::Unchanged;
        }
        match write_file(dir, NAVIGATOR_FILE, &text) {
            Ok(()) => {
                self.saved = Some(text);
                Saved::Written
            }
            Err(error) => {
                let notice = (!self.failure_reported).then(|| format!("The navigator couldn't be saved ({error})."));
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
    write_temp(dir, tmp, text)?;
    std::fs::rename(tmp, path)
}

fn write_temp(dir: &Path, tmp: &Path, text: &str) -> std::io::Result<()> {
    use std::io::Write as _;
    std::fs::create_dir_all(dir)?;
    let mut f = std::fs::File::create(tmp)?;
    f.write_all(text.as_bytes())?;
    f.sync_all()
}
```

## The history

While the history records, each page the user visits is recorded in
`history.toml` in the data folder (D168): a TOML file, one `[[visit]]`
table per visit, appended, never rewritten, so a growing history stays
cheap to add to (an appended array of tables is still valid TOML). The
history is a member of the trust switch (`Member::History`): it records
while trusted and never while untrusted (D167: untrusted mode is read as
close to private browsing), unless the user fixed it at always or never
recording. The file is read once, at launch, and its visits kept in
memory with those written since, for the pane's History tab (M6 T36,
under "The pane's History and Favorites tabs"), which shows them
whatever the trust switch is: they are the user's own record.

A visit is the commit of a top-level load of a web page's view, which
main reports: a typed address, a link, back, forward, reload, a redirect's
end, a saved page selected. A frame's load isn't one (wry reports the main
frame's only), nor a change inside the page (a fragment, `pushState`),
which commits nothing. It holds the address, the page's title if one is
known, and the time of the commit in Unix seconds.

```rust
#[derive(Clone, Debug, PartialEq)]
pub struct Visit {
    pub url: String,
    pub title: Option<String>,
    pub at: u64,
}
```

At the commit the new page's title isn't known yet: the engine reports it
once the page has given it, which for a small page can be after its load
has finished (seen in the `history` scenario: a page whose `<title>` is
its first line finished first). So a visit waits for its title, and is
written at the first of: the page's first title that isn't empty (with
it), the end of its view (`end`), its page's next commit, and the
history's end (the browser's), each without one. Waiting costs nothing on
disk; a visit still waiting when the browser crashes is lost.

`History` holds the folder; whether visits are recorded, which is off for
this run when a damaged file couldn't be moved aside, so it is never
appended to; the visits the file holds, in its order, read at launch,
with each written since (`visits`), and `generation`, a count that moves
on with every change to them (a visit written, a removal, clearing), by
which the pane's list knows it must be worked out again; the visit
waiting for each page, by page id; and whether a failed write has been
reported yet.

```rust
pub struct History {
    dir: PathBuf,
    recording: bool,
    visits: Vec<Visit>,
    generation: u64,
    waiting: std::collections::HashMap<String, Visit>,
    failure_reported: bool,
}
```

```rust
const HISTORY_FILE: &str = "history.toml";
```

What an event did to the file: nothing, a visit written, or an append that
failed, with the error and, the first time in a run, the notice for the
pane.

```rust
pub enum Appended {
    Nothing,
    Written(Visit),
    Failed { error: std::io::Error, notice: Option<String> },
}
```

`open` reads the file once, at launch (`check_history`), checking it and
keeping its visits. A file that can't be read, or isn't a history this
browser writes, is damaged, and is set aside as a damaged navigator file is
(D31, D44): renamed with a timestamp, kept whole, and the pane says so;
visits go on into a new file, and the list starts empty. If it can't even
be moved aside, recording is off, so the file is never appended to. The
check reads the whole file, so a launch takes longer the longer the
history grows.

```rust
impl History {
    pub fn open(dir: &Path) -> (History, Option<SetAside>) {
        let history = |recording: bool, visits: Vec<Visit>| History {
            dir: dir.to_path_buf(),
            recording,
            visits,
            generation: 0,
            waiting: std::collections::HashMap::new(),
            failure_reported: false,
        };
        let why = match std::fs::read_to_string(dir.join(HISTORY_FILE)).map(|text| check_history(&text)) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return (history(true, Vec::new()), None),
            Err(e) => e.to_string(),
            Ok(Err(why)) => why,
            Ok(Ok(visits)) => return (history(true, visits), None),
        };
        let aside = set_history_aside(dir, &why);
        (history(aside.saving, Vec::new()), Some(aside))
    }

    pub fn visits(&self) -> &[Visit] {
        &self.visits
    }

    pub fn generation(&self) -> u64 {
        self.generation
    }
}
```

A history this browser writes is TOML whose top level holds only
`version`, which is 1, and `visit`, a list of tables; each visit holds a
`url`, a `time` that is a date-time with its offset, and maybe a `title`,
the strings strings, and nothing else. An empty file is a history with
nothing in it. Each visit is kept as it is read, its time as Unix
seconds (`unix_of`), in the file's order.

```rust
fn check_history(text: &str) -> Result<Vec<Visit>, String> {
    let doc: toml::Table = toml::from_str(text).map_err(|e| damaged(e).0)?;
    let mut out = Vec::new();
    for (key, value) in &doc {
        match key.as_str() {
            "version" if value.as_integer() == Some(1) => {}
            "version" => return Err(format!("unknown format version {value}")),
            "visit" => {
                let visits = value.as_array().ok_or("visit isn't a list of tables")?;
                for visit in visits {
                    out.push(check_visit(visit)?);
                }
            }
            other => return Err(format!("unknown key {other}")),
        }
    }
    Ok(out)
}

fn check_visit(visit: &toml::Value) -> Result<Visit, String> {
    let visit = visit.as_table().ok_or("a visit isn't a table")?;
    for (key, value) in visit {
        let sound = match key.as_str() {
            "url" | "title" => value.is_str(),
            "time" => value.as_datetime().and_then(unix_of).is_some(),
            _ => false,
        };
        if !sound {
            return Err(format!("a visit's {key} isn't one this browser writes"));
        }
    }
    let url = visit.get("url").and_then(toml::Value::as_str);
    let at = visit.get("time").and_then(toml::Value::as_datetime).and_then(unix_of);
    let (Some(url), Some(at)) = (url, at) else { return Err("a visit has no url or no time".to_string()) };
    let title = visit.get("title").and_then(toml::Value::as_str).map(str::to_string);
    Ok(Visit { url: url.to_string(), title, at })
}
```

`unix_of` is a TOML date-time with a date, a time and an offset as Unix
seconds, the inverse of `rfc3339` (`days_from_civil`, Howard Hinnant's
algorithm again, the other way), less its offset, and the fraction of a
second dropped; a date-time missing any of the three, or before 1970, is
none, so it isn't one this browser writes.

```rust
fn unix_of(t: &toml::value::Datetime) -> Option<u64> {
    let (date, time, offset) = (t.date?, t.time?, t.offset?);
    let minutes = match offset {
        toml::value::Offset::Z => 0,
        toml::value::Offset::Custom { minutes } => i64::from(minutes),
    };
    let days = days_from_civil(i64::from(date.year), i64::from(date.month), i64::from(date.day));
    let secs = days * 86_400 + i64::from(time.hour) * 3_600 + i64::from(time.minute) * 60 + i64::from(time.second) - minutes * 60;
    u64::try_from(secs).ok()
}

fn days_from_civil(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = y.div_euclid(400);
    let yoe = y.rem_euclid(400);
    let mp = if m > 2 { m - 3 } else { m + 9 };
    let doy = (153 * mp + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146_097 + doe - 719_468
}
```

`set_history_aside` renames a damaged file `history.toml.damaged-<stamp>`
and gives the notice for it; when the rename fails, recording goes off,
and the notice says that it couldn't be moved aside either. It is the
navigator's `set_aside` with the history's words.

```rust
fn set_history_aside(dir: &Path, why: &str) -> SetAside {
    let stamp = Clock::unix_nanos();
    let kept_name = format!("{HISTORY_FILE}.damaged-{stamp}");
    let kept = dir.join(&kept_name);
    let (notice, saving) = match std::fs::rename(dir.join(HISTORY_FILE), &kept) {
        Ok(()) => (
            format!("Your history couldn't be read ({why}). The file was kept as {kept_name}, and a new history starts."),
            true,
        ),
        Err(e) => (
            format!(
                "Your history couldn't be read ({why}) or moved aside ({e}): \
                 no visits are recorded until the browser restarts."
            ),
            false,
        ),
    };
    SetAside { kept, saving, notice }
}
```

`commit` is told of each commit of a web page's view: the page's id, the
address, whether the visit is to be recorded (`record`: the history's
member's form, `TrustLinks::looser`), and the time. It first writes
the visit waiting for the page, if one is (the page's next commit is one
of its ends), and answers what that did. Then, if recorded and the address
is a web page's (`recorded`) and within the rows' bound (`MAX_URL`: one
over it is refused whole, as `set_url` refuses it), the new visit waits
for its title.
Not recorded, nothing waits, so nothing of that visit can reach the
file later. A visit that waits when the setting changes is written at
its end as any other: it was committed while recording.

```rust
impl History {
    pub fn commit(&mut self, page: &str, url: &str, record: bool, at: u64) -> Appended {
        let before = self.end(page);
        if record && url.len() <= MAX_URL && recorded(url) {
            self.waiting.insert(page.to_string(), Visit { url: url.to_string(), title: None, at });
        }
        before
    }
}
```

Only web pages' addresses are recorded: `http`, `https` and `file`. A page
opened with no address, `about:blank`, isn't a visit, and a `data:`
address holds the page itself, which can be large.

```rust
fn recorded(url: &str) -> bool {
    Url::parse(url).is_ok_and(|u| matches!(u.scheme(), "http" | "https" | "file"))
}
```

`title` is told of each title a page reports, as it came from the page:
bounded as the rows bound it (`bounded_title`), the first that isn't
empty then writes the page's waiting visit with it. A later title, or one with no
visit waiting, writes nothing. `end` writes the page's waiting visit
without a title: main calls it when the page's view ends.

```rust
impl History {
    pub fn title(&mut self, page: &str, title: &str) -> Appended {
        let title = bounded_title(title);
        if title.is_empty() {
            return Appended::Nothing;
        }
        match self.waiting.remove(page) {
            Some(visit) => self.append(Visit { title: Some(title), ..visit }),
            None => Appended::Nothing,
        }
    }

    pub fn end(&mut self, page: &str) -> Appended {
        match self.waiting.remove(page) {
            Some(visit) => self.append(visit),
            None => Appended::Nothing,
        }
    }
}
```

When the history is dropped, the browser is ending, and every visit still
waiting is written, oldest first, without its title; there is no one left
to tell of a failure.

```rust
impl Drop for History {
    fn drop(&mut self) {
        let mut waiting: Vec<Visit> = self.waiting.drain().map(|(_, v)| v).collect();
        waiting.sort_by_key(|v| v.at);
        for visit in waiting {
            let _ = self.append(visit);
        }
    }
}
```

`append` adds one visit to the end of the file, opened for appending only,
so what is there is never rewritten; a file that is new or empty is begun
with `version = 1`, which lets a later format be recognised. The visit's
text goes in one write. Two copies of Mako on one data folder could both
find the file empty and both write `version = 1`; the file is then
damaged, and set aside at the next launch. Each table begins with an empty line, so even
after a write cut short (a full disk) the next visit starts a line of its
own; the file is then damaged, and set aside at the next launch. An
append that fails is reported, with a notice the first time in a run, and
the visit is not kept: the next one is tried as usual. A visit written
is kept in the list too (`visits`). With recording off, nothing is
written.

```rust
impl History {
    fn append(&mut self, visit: Visit) -> Appended {
        if !self.recording {
            return Appended::Nothing;
        }
        match append_visit(&self.dir, &visit) {
            Ok(()) => {
                self.visits.push(visit.clone());
                self.generation += 1;
                Appended::Written(visit)
            }
            Err(error) => {
                let notice = (!self.failure_reported).then(|| format!("A visit couldn't be added to your history ({error})."));
                self.failure_reported = true;
                Appended::Failed { error, notice }
            }
        }
    }
}

fn append_visit(dir: &Path, visit: &Visit) -> std::io::Result<()> {
    use std::io::Write as _;
    std::fs::create_dir_all(dir)?;
    let mut file = std::fs::OpenOptions::new().append(true).create(true).open(dir.join(HISTORY_FILE))?;
    let head = if file.metadata()?.len() == 0 { "version = 1\n" } else { "" };
    file.write_all(format!("{head}{}", visit_toml(visit)).as_bytes())
}
```

A visit's table: its address and title as TOML strings (`toml` writes
them, escapes included), and its time as a TOML offset date-time, which is
RFC 3339, in UTC (`rfc3339`), with no quotes: a date-time, not text.

```rust
fn visit_toml(visit: &Visit) -> String {
    let string = |text: &str| toml::Value::String(text.to_string()).to_string();
    let title = visit.title.as_deref().map(|t| format!("title = {}\n", string(t))).unwrap_or_default();
    format!("\n[[visit]]\nurl = {}\n{title}time = {}\n", string(&visit.url), rfc3339(visit.at))
}
```

`rfc3339` writes Unix seconds as a date and time in UTC, to the second,
`YYYY-MM-DDTHH:MM:SSZ`. The date is the proleptic Gregorian calendar's,
from the days since the epoch (`civil_from_days`, Howard Hinnant's
algorithm, which needs no loop and no table: it counts in 400-year eras,
whose days are always 146 097, from a year that begins on 1 March, so the
leap day is the year's last).

```rust
pub fn rfc3339(secs: u64) -> String {
    let (days, rest) = (secs / 86_400, secs % 86_400);
    let (y, m, d) = civil_from_days(days as i64);
    format!("{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}Z", rest / 3_600, rest % 3_600 / 60, rest % 60)
}

fn civil_from_days(days: i64) -> (i64, i64, i64) {
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1_460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + i64::from(m <= 2);
    (y, m, d)
}
```

`clear` empties the history (D180's Clear Browsing Data…): the visits
waiting are dropped, and so are those kept in memory, the file is removed, so the next visit begins a new
one, and so is every damaged history set aside, this run's or an earlier
one's (`history.toml.damaged-*`), since they hold old visits (T6 review,
round 2). Nothing else in the folder is touched. With the file gone,
recording is on again, even if it was off: what it guarded against, a
damaged file that couldn't be moved aside, is gone. A file that can't be
removed is the error, after the others have been tried.

```rust
impl History {
    pub fn clear(&mut self) -> std::io::Result<()> {
        self.waiting.clear();
        self.visits.clear();
        self.generation += 1;
        let aside = format!("{HISTORY_FILE}.damaged-");
        let mut result = match std::fs::remove_file(self.dir.join(HISTORY_FILE)) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(()),
            done => done,
        };
        if result.is_ok() {
            self.recording = true;
        }
        let entries = match std::fs::read_dir(&self.dir) {
            Ok(entries) => entries,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return result,
            Err(e) => return result.and(Err(e)),
        };
        for entry in entries.flatten() {
            if entry.file_name().to_string_lossy().starts_with(&aside) {
                result = result.and(std::fs::remove_file(entry.path()));
            }
        }
        result
    }
}
```

`remove` takes one item off the history (M6 T36, the Human's ruling of
2026-11-25: items removed one by one, or all with Clear Browsing
Data…). An item of the History tab is an address on a day (under "The
pane's History and Favorites tabs"), so it takes off every visit to that
address on that day, `day` a day as `local_day` counts it, with
`offset` the local time's offset from UTC at a time, in seconds; a
visit of it still waiting for its title is dropped too, so it doesn't
come back when it is written. The visits left are then written over the
file whole, atomically (`write_file`, as the navigator's file is), in
their order, each as it was appended: removing is the one change that
rewrites the history (D168's "nothing is rewritten" holds for visits,
which are appended; a removal can't be appended without a new form in
the file). Nothing removed is `Unchanged`, and so is a removal while
recording is off (a damaged file that couldn't be moved aside, whose
visits were never read): there is nothing in memory to remove, and the
file is never written. A write that fails is reported with its notice
each time: it is the user's own act that failed, and the visits stay
off the list for this run.

```rust
impl History {
    pub fn remove(&mut self, url: &str, day: i64, offset: &dyn Fn(u64) -> i64) -> Saved {
        let on = |v: &Visit| v.url == url && local_day(v.at, offset(v.at)) == day;
        self.waiting.retain(|_, v| !on(v));
        let before = self.visits.len();
        self.visits.retain(|v| !on(v));
        if self.visits.len() == before || !self.recording {
            return Saved::Unchanged;
        }
        self.generation += 1;
        let text: String = std::iter::once("version = 1\n".to_string()).chain(self.visits.iter().map(visit_toml)).collect();
        match write_file(&self.dir, HISTORY_FILE, &text) {
            Ok(()) => Saved::Written,
            Err(error) => {
                let notice = Some(format!("The visit couldn't be removed from your history ({error})."));
                Saved::Failed { error, notice }
            }
        }
    }
}
```

## The settings

What the user sets in the Settings window (D180, D198), kept in
`settings.toml` in the data folder, beside `navigator.toml`:

- **Home address** (`home`, D169): empty for the launcher, or an address,
  as the address field writes it once it has passed the field's checks
  (`home_setting`).
- **Downloads folder** (`downloads`): `None` for the system's Downloads
  folder (D94), or a folder the user chose, which downloads can be written
  to (`writable_folder`).
- **Default zoom** (`zoom`): one of the zoom's levels (`ZOOM_LEVELS`), the
  level a new page starts at; a page that exists keeps its own
  (`Ui::set_settings`).
- **Appearance** (`appearance`, M6 T34): light, dark, or the system's
  (the default), for our own pages and the windows' own parts
  (`Appearance`, below).
- **Terminal: Option as Meta** (`option_as_meta`): whether the Mac's
  Option key is the terminal's Meta, off by default, so Option types
  characters as Mac terminals' convention has it (D166). It is the Mac's
  only: read and kept on Linux too, so one file means the same anywhere,
  but shown and applied only on the Mac.
- **Terminal: Shell** (`shell`): the program a new terminal runs,
  as a full path, or empty (the default) for the account's shell. It is
  started as the account's shell is, as a login shell with no arguments,
  and `$SHELL` names it. A path that isn't a program the account can run when
  a terminal starts falls back to the account's shell for that terminal,
  with a notice (`NoticeKind::ShellFellBack`; `main.md`, "A terminal").
  A change applies to new terminals; one already running keeps its
  shell.
- **Terminal: Font** (`terminal-font`): a family from the installed
  monospace fonts, or empty (the default) for the system's monospace
  font, as the terminal's page drew it before the setting.
- **Terminal: Font size** (`terminal-font-size`): a whole number
  of points from `TERMINAL_FONT_SIZES`, 9 to 32, 13 by default (the size
  the page drew before the setting). The font and its size apply to the
  terminals already running as well as new ones (`main.md`,
  `tell_terminal_font`).
- **Develop: Show Develop menu** (`develop`, D289): whether the Develop
  menu is in the menus (the Mac's menu bar, between History and Window,
  and Linux's ☰ menu), off by default, as Safari's is until its own
  setting turns it on. One toggle, not the Trusted and Secure pair,
  which is for privacy and safety settings only (D291). While it is off
  the Develop menu's items are in no menu and their keys do nothing
  (under "The menus"), and the Settings window doesn't show the
  Terminal group, whose settings are kept and applied all the same: a
  terminal already open stays as it is (D289: a terminal is a page).
- **Trust** (`trust`): what the trust switch switches, each behaviour
  with its own setting (`TrustLinks`, below).
- **At launch** (`trust-at-launch`, D227): whether the switch starts as
  it was at quit (`as-quit`, the default) or always untrusted
  (`always-untrusted`). The switch itself is kept in `navigator.toml`
  (`trusted`), not here.
- **Still to ask** (`ask`): the settings an older file lacked that its
  version required, not yet answered (`Missing`, under "The file's
  text"). Not a setting the Settings window shows: a question kept
  open, each at its safe value, until the user answers it. A value
  edited by hand for a setting still asked is overridden by the safe
  value at launch, and written over at the next save, until the
  question is answered.

The block lists' "Check for updates now", and when they last updated, are
in the panel too, but are the lists' own state (`main.md`, "Block lists"),
not settings: nothing of them is kept here.

The switch at the next launch (D227) is as it was at quit, or always
untrusted. `at_launch` is which, given the switch the navigator kept.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum TrustAtLaunch {
    #[default]
    AsQuit,
    AlwaysUntrusted,
}

impl TrustAtLaunch {
    pub fn at_launch(self, kept: bool) -> bool {
        match self {
            TrustAtLaunch::AsQuit => kept,
            TrustAtLaunch::AlwaysUntrusted => false,
        }
    }
}
```

```rust
#[derive(Debug, Clone, PartialEq)]
pub struct Settings {
    pub home: String,
    pub downloads: Option<PathBuf>,
    pub zoom: f64,
    pub appearance: Appearance,
    pub option_as_meta: bool,
    pub shell: String,
    pub terminal_font: String,
    pub terminal_font_size: u32,
    pub develop: bool,
    pub trust: TrustLinks,
    pub trust_at_launch: TrustAtLaunch,
    pub ask: Vec<Missing>,
}

pub const TERMINAL_FONT_SIZES: std::ops::RangeInclusive<u32> = 9..=32;
pub const DEFAULT_TERMINAL_FONT_SIZE: u32 = 13;

impl Default for Settings {
    fn default() -> Settings {
        Settings {
            home: String::new(),
            downloads: None,
            zoom: DEFAULT_ZOOM,
            appearance: Appearance::default(),
            option_as_meta: false,
            shell: String::new(),
            terminal_font: String::new(),
            terminal_font_size: DEFAULT_TERMINAL_FONT_SIZE,
            develop: false,
            trust: TrustLinks::default(),
            trust_at_launch: TrustAtLaunch::default(),
            ask: Vec::new(),
        }
    }
}
```

### The appearance

The appearance (the Human, 2026-11-25) is light, dark, or the system's,
which is the default: what the system's own switch between light and
dark would do, done for this browser alone. Main gives it to the
platform as the application's appearance (`wrapper::set_appearance`):
on the Mac the application's `NSAppearance` (Aqua, Dark Aqua, or none
for the system's), on Linux GTK's `gtk-application-prefer-dark-theme`.
Every page of ours already follows the engine's light or dark preference
by its style sheet (`prefers-color-scheme`), as it follows the
system's, so none of them is told the choice: the bar, the pane, the
launcher, the Settings window, the right pane, the popup, the error
page, the find bar and the placeholder cards turn as the engine's
preference does, live, with no reload. One thing drawn from a page
keeps the old scheme on the Mac until that page's next load, as it does
after a change of the system's (`wrapper/macos.md`): the active
viewer's outline, whose grey is read from WebKit's under-page colour at
each load. On Linux the outline is read again as the preference changes.
A change of the system's while the browser runs is followed by "the
system's", and Light and Dark hold over it (`main.md`,
`system_theme_changed`). The terminal is dark in either
(its page declares `dark` only, and has no light theme). The windows'
own parts follow too, where the platform draws them from that setting:
the Mac's title bars, menus and sheets; on Linux GTK's own widgets,
such as the folder chooser, and a title bar GTK draws itself (unchecked:
the tests' Xvfb has no window manager and no title bar, and the Mac
isn't run here). What Linux draws in greys of its own stays as it is in
either: the dividers and the dialogs drawn over a page
(`wrapper/linux.md`) are light, as they were under a dark system.

Web pages, which aren't ours, see the same preference
(`prefers-color-scheme`), as they would the system's: a page with a dark
scheme of its own shows it, and one without stays as it is: nothing is
forced dark, no page darkened that didn't ask for it. They see the
choice, not the system's,
because on both platforms the setting is the application's, which each
view in it inherits; keeping web pages on the system's would mean
setting each content view back, which WebKitGTK has no way to do.

`dark` says whether an appearance is dark, given whether the system's
is.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum Appearance {
    #[default]
    System,
    Light,
    Dark,
}

impl Appearance {
    pub fn dark(self, system_dark: bool) -> bool {
        match self {
            Appearance::System => system_dark,
            Appearance::Light => false,
            Appearance::Dark => true,
        }
    }
}
```

### What the trust switch switches

The trust switch is a master switch the user can customize (the Human's
principle, 2026-11-25): it owns no behaviour of its own, but switches a
set of behaviours, its members, each of which has a safer form and a
looser one. Untrusted gives a member its safer form, trusted its looser
one, unless the user fixed it. The members (`Member`), each with where
main applies it:

- **Blocking** (`Blocking`): safer, the block lists' rules are in force in
  a web page's view, beside the local-network guard's; looser, the
  guard's only (D154; `main.md`, `Maker::blocking`).
- **Site data** (`SiteData`): safer, a web page's view keeps its
  cookies, site data and sign-ins in a store of its own in memory,
  which goes at the first of its row closing, quitting and the switch
  flipping; looser, in the saved store every such page shares, kept over
  a restart (D167, D182; `main.md`, `Maker::content_view`). They
  are one member because they are one store: sign-ins are answered by
  the store a view is on, and the shield's one rule keeps them
  together.
- **History** (`History`): safer, no visit is recorded; looser, each is
  appended to `history.toml` (D168; `main.md`, `committed`).
- **Passwords in addresses** (`AddressPasswords`, the Human,
  2026-12-04): an address typed with a password before its host
  (`user:pass@host`, no space). Safer, it is refused, as the request
  policy refuses it (D20), and a notice offers Settings
  (`NoticeKind::PasswordRefused`); looser, it opens: the address is
  loaded without its name and password, which answer the server's first
  request for a sign-in instead, once (`split_sign_in`, `ViewNavigator`'s
  `typed_sign_in`), so the password is never in the field, the history,
  the lanes or a favorite (the Human, 2026-12-04, a1). Text with a space
  that holds a password is refused either way, and a typed address with a
  user name but no password (`https://user@host`) is refused either way
  too (`user_address`).

What isn't a member: the pages loading again at a flip, which follows
from each web page's view taking its rules once, as it is made (D154);
the local-network guard (D133), in force whatever the switch; and our
own views, which the switch never touches.

Each member's setting (`Link`) is one of three: it follows the switch
(the default), or is fixed at its safer form, or at its looser one,
whatever the switch says. A new member, with its safer and looser forms,
joins the set following the switch.

The one open question within the principle (the Human's, 2026-11-25) is
whether a member that doesn't follow the switch is fixed at one form,
as here, or has a form of its own for each side of the switch. Those
four pairs are this setting's three and one more (safer while trusted,
looser while untrusted), so a fourth value would add it with no change
to the file's format.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum Member {
    Blocking,
    SiteData,
    History,
    AddressPasswords,
}

pub const MEMBERS: [Member; 4] = [Member::Blocking, Member::SiteData, Member::History, Member::AddressPasswords];

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize, Deserialize)]
pub enum Link {
    #[default]
    #[serde(rename = "follow-trust")]
    Follows,
    #[serde(rename = "always-safer")]
    Safer,
    #[serde(rename = "always-looser")]
    Looser,
}

impl Link {
    pub fn looser(self, trusted: bool) -> bool {
        match self {
            Link::Follows => trusted,
            Link::Safer => false,
            Link::Looser => true,
        }
    }
}
```

`TrustLinks` is every member's setting. `looser` says which form a
member takes now, given the switch. Blocking and site data are each
given to a web page's view once, as it is made, and never changed in a
living view (D154), so a change to either applies to the pages on screen
only by their loading again in new views, as at a flip; the history's
applies from the next visit on, and passwords in addresses' from the
next address typed (`Member::applies_live`), so a change of either ends
no page. `views_differ`
says whether a change of the settings, from `self` to `to`, with the
switch at `trusted`, changes what a web page's view made now would take:
main then ends every web page, as a flip does, and only then. With no
block lists installed yet (`lists` false: a first launch before its
download) a view takes none either way, so blocking's form changes
nothing a view takes; once a set comes into force it is swapped into
every living view that blocks by then (`main.md`, `refresh_blocking`),
which a view made while it didn't has no lists to lose.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub struct TrustLinks {
    pub blocking: Link,
    pub site_data: Link,
    pub history: Link,
    pub address_passwords: Link,
}

impl Member {
    pub fn key(self) -> &'static str {
        match self {
            Member::Blocking => "blocking",
            Member::SiteData => "site-data",
            Member::History => "history",
            Member::AddressPasswords => "address-passwords",
        }
    }

    pub fn name(self) -> &'static str {
        match self {
            Member::Blocking => "Blocking",
            Member::SiteData => "Site data",
            Member::History => "History",
            Member::AddressPasswords => "Passwords in addresses",
        }
    }

    pub fn safer_label(self) -> &'static str {
        match self {
            Member::Blocking => "Always block",
            Member::SiteData => "Never keep",
            Member::History => "Never record",
            Member::AddressPasswords => "Never open",
        }
    }

    pub fn applies_live(self) -> bool {
        matches!(self, Member::History | Member::AddressPasswords)
    }
}

impl TrustLinks {
    pub fn get(&self, member: Member) -> Link {
        match member {
            Member::Blocking => self.blocking,
            Member::SiteData => self.site_data,
            Member::History => self.history,
            Member::AddressPasswords => self.address_passwords,
        }
    }

    pub fn with(mut self, member: Member, link: Link) -> TrustLinks {
        match member {
            Member::Blocking => self.blocking = link,
            Member::SiteData => self.site_data = link,
            Member::History => self.history = link,
            Member::AddressPasswords => self.address_passwords = link,
        }
        self
    }

    pub fn looser(&self, member: Member, trusted: bool) -> bool {
        self.get(member).looser(trusted)
    }

    pub fn views_differ(&self, to: &TrustLinks, trusted: bool, lists: bool) -> bool {
        MEMBERS
            .into_iter()
            .filter(|&m| !m.applies_live() && (lists || m != Member::Blocking))
            .any(|m| self.looser(m, trusted) != to.looser(m, trusted))
    }
}
```

### The file's text

The file is TOML, as `navigator.toml` is, with its format's version first
(D31's way), then every setting, each as one line a user can read and
edit by hand: `home` and `downloads` as text (empty for the default),
`zoom` as a number, `appearance` as `"system"`, `"light"` or `"dark"`,
`option-as-meta` as `true` or `false`, `shell` and `terminal-font` as
text (empty for the default), `terminal-font-size` as a whole number,
`develop` as `true` or `false`, `trust-at-launch` as
`"as-quit"` or `"always-untrusted"`, then, only while a question is
open, `ask`, a list of the settings still to ask about, each by its
key (`"trust-at-launch"`, `"trust.history"`), then a table,
`[trust]`, with a line for each member, by its key (`blocking`,
`site-data`, `history`, `address-passwords`), whose value is its setting: `"follow-trust"`,
`"always-safer"` or `"always-looser"`. A folder is
written as its path's text; one whose path isn't valid UTF-8 is never
chosen (`main.md`, "The settings"), so none is lost here.

The version is 5 (by D230's rule, the Human, 2026-12-04, Q1):
every key above is in every current file, since this browser writes
them all, so one missing is damage, not a file from before the setting.
An older file came before a setting: version 1 before the rule, written
as its settings were added, version 2 before passwords in addresses
(`address-passwords`), version 3 before the terminal's Shell, Font
and Font size, and version 4 before Show Develop menu (`develop`). What
each version required (`required_in`) is what this browser wrote in it:
version 1 nothing; version 2 the seven keys it had (`REQUIRED_SINCE_2`)
and the members blocking, site data and history; version 3 those and
passwords in addresses; version 4 those and the terminal's three
(`REQUIRED_SINCE_4`). A key an older file lacks that its version didn't
require came after it, and is its default (the account's shell, the
system's monospace font at 13 points, the Develop menu off, and in a
version-1 file `trust-at-launch` as it was at quit and a member
following the switch), and the file is written again at once as the
current version (`SettingsFile::read`), silently. A key its version
required is missing by damage, not age (the Human's ruling on W1's
review, 2026-12-08). `trust-at-launch` or a `[trust]` member so missing
is a question (`Missing`): the setting takes its safe value meanwhile
(Always untrusted, so Mako launches untrusted; a member always at its
safer form), the notice pane asks with the setting's own choices
(`NoticeKind::SettingMissing`), and only an answer settles it: the
notice's button, or that setting set in the Settings window. Until then
a relaunch asks again: the older file is left as it is, and once
another change is saved, version 5 keeps the question open (`ask`, read
again at each launch, its settings at their safe values whatever the
file says). One question answered leaves the others open. Any other key so missing is damage,
reported as `missing` as in a current file. A setting added later comes
with the next version, read the same way.

```rust
pub const SETTINGS_VERSION: u32 = 5;

#[derive(Serialize)]
struct SettingsText<'a> {
    version: u32,
    home: &'a str,
    downloads: String,
    zoom: f64,
    appearance: Appearance,
    #[serde(rename = "option-as-meta")]
    option_as_meta: bool,
    shell: &'a str,
    #[serde(rename = "terminal-font")]
    terminal_font: &'a str,
    #[serde(rename = "terminal-font-size")]
    terminal_font_size: u32,
    develop: bool,
    #[serde(rename = "trust-at-launch")]
    trust_at_launch: TrustAtLaunch,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    ask: Vec<String>,
    trust: std::collections::BTreeMap<&'static str, Link>,
}

impl Settings {
    pub fn to_toml(&self) -> String {
        let downloads = self.downloads.as_deref().map(|d| d.to_string_lossy().into_owned()).unwrap_or_default();
        let trust = MEMBERS.into_iter().map(|m| (m.key(), self.trust.get(m))).collect();
        let text = SettingsText {
            version: SETTINGS_VERSION,
            home: &self.home,
            downloads,
            zoom: self.zoom,
            appearance: self.appearance,
            option_as_meta: self.option_as_meta,
            shell: &self.shell,
            terminal_font: &self.terminal_font,
            terminal_font_size: self.terminal_font_size,
            develop: self.develop,
            trust_at_launch: self.trust_at_launch,
            ask: self.ask.iter().enumerate().filter(|(i, m)| !self.ask[..*i].contains(m)).map(|(_, m)| m.key()).collect(),
            trust,
        };
        toml::to_string(&text).expect("the settings are strings, numbers, flags, a list of strings and a table of strings")
    }
}
```

### Reading it, value by value

`from_toml` reads the file value by value, unlike the navigator's file,
which is one structure and stands or falls whole: one setting that can't
be used doesn't cost the others. It gives the settings and the problems
found, one line each, naming its key:

- A file that isn't TOML, has no version, or has one this browser doesn't
  know (one a later browser wrote) can't be read at all: every setting is
  its default, and nothing of it is taken. Versions 1 to 4 are read as
  the current version is, but for what a missing key means (below), and
  are marked `older`.
- Otherwise each key is read on its own, and a value that can't be used
  is its default, with the reason: a Home address the address field would
  refuse (with the field's own reason, `Refused::reason`), a downloads
  folder that isn't a full path, or that isn't simply not found and
  Choose… would refuse (`downloads_choice`: not a folder, not writable,
  or an I/O error reaching it, such as a path through a file or one the
  user may not look in), a zoom that isn't one of the levels, an
  appearance that isn't `system`, `light` or `dark`, a Shell that isn't
  a full path or holds a control character (`shell_setting`, reported
  as `not a full path` as a downloads folder's is), a Font that isn't one line of text
  (`font_family_setting`), a Font size that isn't a whole number from 9
  to 32, a Show Develop menu that isn't `true` or `false`, an At launch
  value that isn't `as-quit` or `always-untrusted`,
  or a value of the wrong type. A Shell that is a full path is kept
  whether or not a program is there now, as a downloads folder not
  found is: it is checked as each terminal starts. So is a Font that
  isn't installed now. A key missing is its default: unreported in an older
  file that came before the setting (above, "The file's text"); in a
  current file it is damage, reported as `missing`, as a value that
  can't be used is (At launch's among them, `launch`). In an older file
  that its version required, it is asked (`missing`, a list of
  `Missing`) if it is At launch or a member, and otherwise damage, as
  in a current file. A key the format doesn't have is reported, and
  changes nothing.
- `ask`, the questions still open, is read entry by entry, each asked
  once however often it is listed: an entry that isn't
  `trust-at-launch` or `trust.<member>` is reported, and the valid ones
  are asked. One that can't say which were open (not a list, an empty
  one, or none of its entries valid) is reported too, and every trust
  setting is asked, At launch and each member, the safer way: the
  launch is untrusted whatever the file says.
- `[trust]` is read line by line in the same way (`read_trust`): a
  member's setting that isn't one of the three is "follow-trust", and a
  key that isn't a member is reported, each as `trust.<key>`; a member
  missing is as a key missing, above. A version-1 file from before the
  members existed has no table, and every member follows the switch; in
  a current file no table is reported, as is `trust` that isn't a
  table, and every member follows it too.

A downloads folder edited by hand is checked as one chosen is (review
round 1), unless it is not found: only that, the system's own "not
found", following links (`metadata`), is a missing folder (review round
4), so a link to a drive not plugged in is kept, and any other error
reaching it is refused with that error by `downloads_choice`. One not
found at launch (a drive not plugged in) is no bad value but the user's
choice, kept as read (review round 3):
nothing is reported, and a change of another setting writes it back as
it was, so the file is never set aside for it. While it is missing, at
launch or since, each download passes it over for the system's folder
(`wrapper/mod.md`, `in_downloads_folder`), and the Settings window says so
(`main.md`, `push_settings`). A path not valid UTF-8 can't be in the
file's text at all.

At launch is read apart from the rest (`read`, giving a `SettingsRead`),
since the switch at launch depends on it (the Human, 2026-12-01): a file
that can't be read at all, or an At launch value that can't be used, is
`launch_unread`, and Mako then starts untrusted, never as at quit, and
says so with a notice in the right pane ("The notices"), not in the
Sidebar: At launch's own problem is `launch`, kept out of `problems`,
which the Sidebar's notice lists. At launch missing from a current
file is such a value; missing from an older file, or no file at all
(a first launch, `SettingsFile::read`), it is the default, unreported.
`from_toml` gives every problem in one list, At launch's last.

```rust
#[derive(Debug, Clone, PartialEq)]
pub struct SettingsRead {
    pub settings: Settings,
    pub problems: Vec<String>,
    pub launch: Option<String>,
    pub launch_unread: bool,
    pub older: bool,
    pub missing: Vec<Missing>,
}

const REQUIRED_SINCE_2: [&str; 7] = ["home", "downloads", "zoom", "appearance", "option-as-meta", "trust-at-launch", "trust"];

const REQUIRED_SINCE_4: [&str; 10] = [
    "home",
    "downloads",
    "zoom",
    "appearance",
    "option-as-meta",
    "shell",
    "terminal-font",
    "terminal-font-size",
    "trust-at-launch",
    "trust",
];

fn required_in(version: i64) -> (&'static [&'static str], &'static [Member]) {
    match version {
        2 => (&REQUIRED_SINCE_2, &[Member::Blocking, Member::SiteData, Member::History]),
        3 => (&REQUIRED_SINCE_2, &MEMBERS),
        4 => (&REQUIRED_SINCE_4, &MEMBERS),
        _ => (&[], &[]),
    }
}

const SETTINGS_KEYS: [&str; 11] = [
    "home",
    "downloads",
    "zoom",
    "appearance",
    "option-as-meta",
    "shell",
    "terminal-font",
    "terminal-font-size",
    "develop",
    "trust-at-launch",
    "trust",
];

impl Settings {
    pub fn from_toml(text: &str, loads_folders: bool) -> (Settings, Vec<String>) {
        let SettingsRead { settings, mut problems, launch, .. } = Settings::read(text, loads_folders);
        problems.extend(launch);
        (settings, problems)
    }

    pub fn read(text: &str, loads_folders: bool) -> SettingsRead {
        let mut s = Settings::default();
        let whole =
            |s: Settings, why: String| SettingsRead {
                settings: s,
                problems: vec![why],
                launch: None,
                launch_unread: true,
                older: false,
                missing: Vec::new(),
            };
        let table = match text.parse::<toml::Table>() {
            Ok(table) => table,
            Err(e) => return whole(s, format!("the file isn't TOML ({})", e.message())),
        };
        let version = match table.get("version") {
            Some(toml::Value::Integer(v)) if *v == i64::from(SETTINGS_VERSION) => *v,
            Some(toml::Value::Integer(v @ 1..=4)) => *v,
            Some(toml::Value::Integer(v)) => return whole(s, format!("format version {v} isn't one this browser knows")),
            _ => return whole(s, "the file has no format version".to_string()),
        };
        let older = version != i64::from(SETTINGS_VERSION);
        let mut problems = Vec::new();
        let mut launch = None;
        for key in SETTINGS_KEYS.into_iter().filter(|k| !older && !table.contains_key(*k)) {
            match key {
                "trust-at-launch" => launch = Some(format!("{key} (missing)")),
                _ => problems.push(format!("{key} (missing)")),
            }
        }
        for (key, value) in &table {
            let why = match (key.as_str(), value) {
                ("version", _) => None,
                ("trust", toml::Value::Table(t)) => {
                    s.trust = read_trust(t, older, &mut problems);
                    None
                }
                ("trust", _) => Some("not a table".to_string()),
                ("home", toml::Value::String(h)) => match home_setting(h, loads_folders) {
                    Ok(h) => {
                        s.home = h;
                        None
                    }
                    Err(refused) => Some(refused.reason().to_string()),
                },
                ("downloads", toml::Value::String(d)) if d.is_empty() => None,
                ("downloads", toml::Value::String(d)) if !Path::new(d).is_absolute() => Some("not a full path".to_string()),
                ("downloads", toml::Value::String(d))
                    if matches!(std::fs::metadata(d), Err(e) if e.kind() == std::io::ErrorKind::NotFound) =>
                {
                    s.downloads = Some(PathBuf::from(d));
                    None
                }
                ("downloads", toml::Value::String(d)) => match downloads_choice(Path::new(d)) {
                    Ok(()) => {
                        s.downloads = Some(PathBuf::from(d));
                        None
                    }
                    Err(why) => Some(why),
                },
                ("zoom", v) => match zoom_level(v) {
                    Some(level) => {
                        s.zoom = level;
                        None
                    }
                    None => Some(format!("{v} isn't one of the zoom levels")),
                },
                ("option-as-meta", toml::Value::Boolean(on)) => {
                    s.option_as_meta = *on;
                    None
                }
                ("develop", toml::Value::Boolean(on)) => {
                    s.develop = *on;
                    None
                }
                ("shell", toml::Value::String(p)) => match shell_setting(p) {
                    Ok(p) => {
                        s.shell = p;
                        None
                    }
                    Err(why) => Some(why),
                },
                ("terminal-font", toml::Value::String(f)) => match font_family_setting(f) {
                    Ok(f) => {
                        s.terminal_font = f;
                        None
                    }
                    Err(why) => Some(why),
                },
                ("terminal-font-size", v) => match terminal_font_size(v) {
                    Some(size) => {
                        s.terminal_font_size = size;
                        None
                    }
                    None => Some(format!(
                        "{v} isn't a size from {} to {}",
                        TERMINAL_FONT_SIZES.start(),
                        TERMINAL_FONT_SIZES.end()
                    )),
                },
                ("appearance", v) => match v.clone().try_into::<Appearance>() {
                    Ok(a) => {
                        s.appearance = a;
                        None
                    }
                    Err(_) => Some(format!("{v} isn't system, light or dark")),
                },
                ("trust-at-launch", v) => {
                    match v.clone().try_into::<TrustAtLaunch>() {
                        Ok(t) => s.trust_at_launch = t,
                        Err(_) => launch = Some(format!("{key} ({v} isn't as-quit or always-untrusted)")),
                    }
                    None
                }
                ("home" | "downloads" | "shell" | "terminal-font", _) => Some("not text".to_string()),
                ("option-as-meta" | "develop", _) => Some("not true or false".to_string()),
                ("ask", toml::Value::Array(_)) => None,
                ("ask", _) => Some("not a list".to_string()),
                _ => Some("not a setting this browser has".to_string()),
            };
            if let Some(why) = why {
                problems.push(format!("{key} ({why})"));
            }
        }
        let mut missing: Vec<Missing> = Vec::new();
        let mut ask = |m: Missing| {
            if !missing.contains(&m) {
                missing.push(m);
            }
        };
        if let Some(value) = table.get("ask") {
            let keys = value.as_array().map(Vec::as_slice).unwrap_or_default();
            for key in keys.iter().filter(|k| k.as_str().and_then(Missing::from_key).is_none()) {
                problems.push(format!("ask ({key} isn't trust-at-launch or trust.<member>)"));
            }
            let valid: Vec<Missing> = keys.iter().filter_map(|k| k.as_str().and_then(Missing::from_key)).collect();
            if value.is_array() && keys.is_empty() {
                problems.push("ask (no setting to ask about)".to_string());
            }
            if valid.is_empty() {
                // Damaged, it can't say which questions were open: every
                // trust setting is asked, the safer way.
                std::iter::once(Missing::TrustAtLaunch).chain(MEMBERS.map(Missing::Member)).for_each(&mut ask);
            }
            valid.into_iter().for_each(&mut ask);
        }
        let (keys, members) = required_in(version);
        for key in keys.iter().filter(|k| older && !table.contains_key(**k)) {
            match *key {
                "trust-at-launch" => ask(Missing::TrustAtLaunch),
                "trust" => {}
                _ => problems.push(format!("{key} (missing)")),
            }
        }
        if let Some(trust) = table.get("trust").map_or(Some(None), |t| t.as_table().map(Some)) {
            for &m in members.iter().filter(|m| older && trust.is_none_or(|t| !t.contains_key(m.key()))) {
                ask(Missing::Member(m));
            }
        }
        for &m in &missing {
            match m {
                Missing::TrustAtLaunch => s.trust_at_launch = TrustAtLaunch::AlwaysUntrusted,
                Missing::Member(m) => s.trust = s.trust.with(m, Link::Safer),
            }
        }
        s.ask = missing.clone();
        let launch_unread = launch.is_some();
        SettingsRead { settings: s, problems, launch, launch_unread, older, missing }
    }
}
```

`read_trust` reads the `[trust]` table: each member's setting, and a
problem for each line it can't use, and, in a current file, for each
member missing.

```rust
fn read_trust(table: &toml::Table, older: bool, problems: &mut Vec<String>) -> TrustLinks {
    let mut links = TrustLinks::default();
    for m in MEMBERS.into_iter().filter(|m| !older && !table.contains_key(m.key())) {
        problems.push(format!("trust.{} (missing)", m.key()));
    }
    for (key, value) in table {
        let member = MEMBERS.into_iter().find(|m| m.key() == key);
        let link = value.clone().try_into::<Link>();
        match (member, link) {
            (Some(m), Ok(link)) => links = links.with(m, link),
            (Some(_), Err(_)) => problems.push(format!("trust.{key} ({value} isn't follow-trust, always-safer or always-looser)")),
            (None, _) => problems.push(format!("trust.{key} (not a member of the trust switch this browser has)")),
        }
    }
    links
}
```

A zoom read is one of the levels, as a number: an integer is its level (2
is 2.0), and a number within a hair of a level is that level, so a level
written by hand as `0.67` is the step it names. `zoom_step` is the same
for the Settings window's number.

```rust
fn zoom_level(value: &toml::Value) -> Option<f64> {
    match value {
        toml::Value::Float(f) => zoom_step(*f),
        toml::Value::Integer(i) => zoom_step(*i as f64),
        _ => None,
    }
}

fn zoom_step(level: f64) -> Option<f64> {
    ZOOM_LEVELS.into_iter().find(|l| (l - level).abs() < 1e-9)
}
```

A terminal's font size read is a whole number of points from
`TERMINAL_FONT_SIZES`: an integer, not a float, so `13.5` is no size.
`font_size_step` is the same for the Settings window's number.

```rust
fn terminal_font_size(value: &toml::Value) -> Option<u32> {
    match value {
        toml::Value::Integer(i) => u32::try_from(*i).ok().and_then(font_size_step),
        _ => None,
    }
}

pub fn font_size_step(size: u32) -> Option<u32> {
    TERMINAL_FONT_SIZES.contains(&size).then_some(size)
}
```

### Checking what the user sets

`home_setting` is a Home address as the user typed it, checked as an
address only (`address_only`, D215): a search is only text typed in the
address field, so a word saved as Home is refused rather than searched.
Blank is the launcher, and a valid address is kept as the field writes
it (`example.com` as `https://example.com/`).

```rust
pub fn home_setting(input: &str, loads_folders: bool) -> Result<String, Refused> {
    let input = input.trim();
    if input.is_empty() {
        return Ok(String::new());
    }
    address_only(input, loads_folders)
}
```

`shell_setting` is a Shell as the user typed it or the file holds it.
A control character anywhere is refused first, so a tab alone is no
blank: Unix allows one in a path, but Mako refuses it in a Shell, as
in a Font. Then blank (spaces only, or nothing) is the account's
shell, and anything else is kept whole, not trimmed, and must be a
full path (a space, at either end too, is part of the path, never a
break between arguments: a Shell takes no arguments). Whether the path is a program that
can be run is asked of the system (`viewer::runnable_shell`) by main,
as the Settings window sets it and as each terminal starts, not here:
a shell on a disk not mounted at launch is kept.

```rust
pub fn shell_setting(input: &str) -> Result<String, String> {
    if input.chars().any(char::is_control) {
        return Err("a path with a control character, which Mako refuses in a Shell".to_string());
    }
    if input.trim().is_empty() {
        return Ok(String::new());
    }
    if !Path::new(input).is_absolute() {
        return Err("not a full path".to_string());
    }
    Ok(input.to_string())
}
```

`font_family_setting` is a terminal font family's name as the file
holds it or the Settings window sends it, trimmed: blank is the system's
monospace font, and a name is one line of text with no control
character, no longer than `MAX_FONT_FAMILY` bytes. Whether that family
is installed isn't asked here: one uninstalled since is kept, as the
user's choice, shown in the Settings window as not installed, and the
terminal's page draws in the system's monospace font while it is
missing (`assets/terminal/terminal.html`).

```rust
pub const MAX_FONT_FAMILY: usize = 200;

pub fn font_family_setting(input: &str) -> Result<String, String> {
    let input = input.trim();
    if input.len() > MAX_FONT_FAMILY {
        return Err(format!("a font family's name is at most {MAX_FONT_FAMILY} bytes"));
    }
    if input.chars().any(char::is_control) {
        return Err("not a font family's name".to_string());
    }
    Ok(input.to_string())
}
```

`font_families` is the list the Settings window offers: the installed
monospace families as the platform lists them
(`wrapper::monospace_families`: pango's on Linux, which are
fontconfig's; AppKit's fixed-pitch fonts on the Mac), each once, in
alphabetical order whatever the case, leaving out any name the setting
couldn't hold.

```rust
pub fn font_families(names: impl IntoIterator<Item = String>) -> Vec<String> {
    let mut names: Vec<String> = names.into_iter().filter(|n| font_family_setting(n).is_ok_and(|f| !f.is_empty() && f == *n)).collect();
    names.sort_by(|a, b| a.to_lowercase().cmp(&b.to_lowercase()).then_with(|| a.cmp(b)));
    names.dedup();
    names
}
```

`writable_folder` says whether downloads can be written to a folder, or
why not: a full path to a folder, in which a file can be made. That is
tried, not guessed from the folder's permissions, which say nothing of a
read-only file system or of root (Linux's `/proc` refuses a new file to
root too): an empty file of a name of its own (the process's id and a
count, so no two checks share one) is made, and removed at once.

```rust
pub fn writable_folder(path: &Path) -> Result<(), String> {
    if !path.is_absolute() {
        return Err("it isn't a full path".to_string());
    }
    match std::fs::metadata(path) {
        Ok(m) if m.is_dir() => {}
        Ok(_) => return Err("it isn't a folder".to_string()),
        Err(e) => return Err(e.to_string()),
    }
    static PROBES: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    let n = PROBES.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    let probe = path.join(format!(".mako-writable-{}-{n}", std::process::id()));
    match std::fs::OpenOptions::new().write(true).create_new(true).open(&probe) {
        Ok(_) => {
            let _ = std::fs::remove_file(&probe);
            Ok(())
        }
        Err(e) => Err(format!("it can't be written to ({e})")),
    }
}
```

`downloads_choice` is whether a folder can be the downloads folder: one
`settings.toml` can hold as text (its path valid UTF-8) that downloads
can be written to (`writable_folder`). Choose… and the file are checked
by it alike.

```rust
pub fn downloads_choice(path: &Path) -> Result<(), String> {
    if path.to_str().is_none() {
        return Err("its name can't be written in settings.toml".to_string());
    }
    writable_folder(path)
}
```

What the system's folder chooser answered (`Container::choose_folder`):
nothing, the user having cancelled; a folder on this computer; or a place
with no local path (a network share GTK's chooser shows by its address,
or a URL AppKit's panel gives with no path), which downloads can't be
written to by a path, so it is refused, said, not taken for a cancel
(review round 1).

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum FolderChoice {
    Cancelled,
    Folder(PathBuf),
    NotLocal,
}
```

### Reading and saving the file

`SettingsFile` is `settings.toml` in the data folder. It holds the folder;
`saved`, the settings' text as the file holds them, so an unchanged
setting is never written; whether a damaged file is still there to be
set aside before the first write (`aside`); and whether a failed save has
been reported yet.

```rust
pub struct SettingsFile {
    dir: PathBuf,
    saved: Option<String>,
    aside: bool,
    failure_reported: bool,
    launch_unread: bool,
}

const SETTINGS_FILE: &str = "settings.toml";
```

`read` reads the file at launch. No file is every default, as written:
nothing is written until a setting changes. A file read with no problem
is its settings. A file with problems (or one that can't be read) is
handled as the navigator's damaged file is, so nothing the user had is
lost (D31), but value by value: the settings are what could be read,
each other at its default (but a trust setting still to choose, at its
safer value, `ask`), and the pane's notice names what couldn't be, and
says so: "They are at their defaults", with "; trust settings still to
choose are at their safer values" while a question is open. The file itself is left as it is, for the user to see or mend by
hand: nothing is written at launch (but for an older file's update,
below, which keeps every value as written), and a relaunch reads it the
same way. Only the first change of a setting sets it aside, kept as
`settings.toml.damaged-<stamp>` (`keep_aside`), as the settings are
written in its place, so it is never lost. The notice says so.
At launch is the exception (`Settings::read`): a file that can't be
read, or whose At launch can't be, is `launch_unread`, which main asks
for (`launch_unread`) to start untrusted and give its notice ("The
notices"); its own problem is not in the Sidebar's notice, which is
given only when another setting had one. The file is set aside at the
first change either way. No file at all is a first launch: nothing is
unread.

An older file (`older`: version 1 to 4) is written again at once as
the current version (the Human, 2026-12-04, Q1, D230), so the next
launch reads a current file, unless it asks a question (`missing`):
it is then left as it is, so the next launch asks again, and the
settings it gives hold the safe values and the questions (`ask`). The
first save, an answer or any other change, writes version 5 with the
questions still open in `ask`, so the next launch asks them again too;
an answer takes its own out.
The rewrite only fills in (`migrate`): each key the file lacked is
added at its default, and every value it held is kept as written, a bad
one too (the Human, 2026-12-04), so a bad value is still damage at the
next launch, reported, and a bad At launch still launches untrusted, as
in a current file. It is written as any save is (`write_text`): a
file with problems is set aside first, so the file as the user left it
is kept, and the Sidebar's notice says where it went. A write that fails
leaves the file as it was, read the same way next time, and the
Sidebar's notice says so, as it says a failed save; a later save that
fails is reported too.

```rust
impl SettingsFile {
    pub fn read(dir: &Path, loads_folders: bool) -> (SettingsFile, Settings, Option<String>) {
        let (read, text) = match std::fs::read_to_string(dir.join(SETTINGS_FILE)) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => (
                SettingsRead {
                    settings: Settings::default(),
                    problems: Vec::new(),
                    launch: None,
                    launch_unread: false,
                    older: false,
                    missing: Vec::new(),
                },
                None,
            ),
            Err(e) => (
                SettingsRead {
                    settings: Settings::default(),
                    problems: vec![format!("the file couldn't be read ({e})")],
                    launch: None,
                    launch_unread: true,
                    older: false,
                    missing: Vec::new(),
                },
                None,
            ),
            Ok(text) => (Settings::read(&text, loads_folders), Some(text)),
        };
        let SettingsRead { settings, problems, launch_unread, older, missing, .. } = read;
        let asking = !missing.is_empty();
        let mut file = SettingsFile {
            dir: dir.to_path_buf(),
            saved: Some(settings.to_toml()),
            aside: launch_unread || !problems.is_empty(),
            failure_reported: false,
            launch_unread,
        };
        let rewrite = text.filter(|_| older && !asking).map(|t| file.write_text(&migrate(&t)));
        let failed = match &rewrite {
            Some(Err(e)) => Some(format!("{SETTINGS_FILE} couldn't be updated to this version ({e}); it is read as it was.")),
            _ => None,
        };
        if problems.is_empty() {
            return (file, settings, failed);
        }
        let kept = match (&rewrite, &failed) {
            (Some(Ok(())), _) => format!(
                "{SETTINGS_FILE} was updated to this version with them as written, and the old file was kept beside the new one as {SETTINGS_FILE}.damaged-…."
            ),
            (_, Some(failed)) => format!(
                "{failed} It is left as it is until a setting is changed, and then kept beside it as {SETTINGS_FILE}.damaged-…."
            ),
            _ => format!("{SETTINGS_FILE} is left as it is until a setting is changed, and then kept beside it as {SETTINGS_FILE}.damaged-…."),
        };
        let safer = if settings.ask.is_empty() { "" } else { "; trust settings still to choose are at their safer values" };
        let notice = format!("Some settings couldn't be read: {}. They are at their defaults{safer}. {kept}", problems.join("; "));
        (file, settings, Some(notice))
    }

    pub fn launch_unread(&self) -> bool {
        self.launch_unread
    }
}
```

`migrate` is an older file's text as the current version: the version first,
then each setting in the order `to_toml` writes them, a key the file
lacked at its default and a key it held with its value as written,
whatever it is; then any key the format doesn't have, kept too; then
the tables, `[trust]` with each member it lacked at its default. A
`trust` that isn't a table is kept as it is. The text is TOML already
(an `older` file parsed), so only its layout and comments change.

```rust
fn migrate(text: &str) -> String {
    let Ok(mut table) = text.parse::<toml::Table>() else { return text.to_string() };
    let defaults: toml::Table = Settings::default().to_toml().parse().expect("our own settings' text is TOML");
    table.remove("version");
    if let (Some(toml::Value::Table(trust)), Some(toml::Value::Table(all))) = (table.get_mut("trust"), defaults.get("trust")) {
        for (member, link) in all {
            trust.entry(member.clone()).or_insert_with(|| link.clone());
        }
    }
    let others: Vec<String> = table.keys().filter(|k| !SETTINGS_KEYS.contains(&k.as_str())).cloned().collect();
    let (mut values, mut tables) = (format!("version = {SETTINGS_VERSION}\n"), String::new());
    for key in SETTINGS_KEYS.into_iter().map(str::to_string).chain(others) {
        let Some(value) = table.remove(&key).or_else(|| defaults.get(&key).cloned()) else { continue };
        let line = toml::to_string(&toml::Table::from_iter([(key, value)])).expect("a value read from TOML writes as TOML");
        if line.starts_with('[') {
            tables.push('\n');
            tables.push_str(&line);
        } else {
            values.push_str(&line);
        }
    }
    values + &tables
}
```

`save` writes the settings when they changed (their text compared with
`saved`). A failure leaves the change in memory, for this run, and is
reported once in the pane.

`write_text` writes the file as the navigator's file is written: a
temporary file in the same folder, synced, then renamed over the old
one (`write_temp`), so a write that fails leaves the old file whole. A
damaged file still there is set aside first, once, by a second name
(`keep_aside`: a hard link, or a copy where the folder can't hold one),
and only once the temporary file is written; the rename then replaces
the damaged file. So a failure at any step leaves `settings.toml` there,
either as it was or as the new settings, never no file: the
temporary file is removed, and so is the copy set aside if the rename
fails, and the next save tries again.

```rust
impl SettingsFile {
    pub fn save(&mut self, settings: &Settings) -> Saved {
        let text = settings.to_toml();
        if self.saved.as_ref() == Some(&text) {
            return Saved::Unchanged;
        }
        match self.write_text(&text) {
            Ok(()) => {
                self.saved = Some(text);
                Saved::Written
            }
            Err(error) => {
                let notice = (!self.failure_reported).then(|| format!("The settings couldn't be saved ({error})."));
                self.failure_reported = true;
                Saved::Failed { error, notice }
            }
        }
    }

    fn write_text(&mut self, text: &str) -> std::io::Result<()> {
        let path = self.dir.join(SETTINGS_FILE);
        let tmp = self.dir.join(format!("{SETTINGS_FILE}.tmp-{}", std::process::id()));
        let written = write_temp(&self.dir, &tmp, text).and_then(|()| {
            let kept = if self.aside { keep_aside(&self.dir, &path)? } else { None };
            std::fs::rename(&tmp, &path).inspect_err(|_| {
                if let Some(kept) = &kept {
                    let _ = std::fs::remove_file(kept);
                }
            })
        });
        match written {
            Ok(()) => self.aside = false,
            Err(_) => {
                let _ = std::fs::remove_file(&tmp);
            }
        }
        written
    }
}

fn keep_aside(dir: &Path, path: &Path) -> std::io::Result<Option<PathBuf>> {
    let kept = dir.join(format!("{SETTINGS_FILE}.damaged-{}", Clock::unix_nanos()));
    match std::fs::hard_link(path, &kept).or_else(|_| std::fs::copy(path, &kept).map(drop)) {
        Ok(()) => Ok(Some(kept)),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(e),
    }
}
```

### The settings in the UI

`Ui::settings` holds them. `start_with` takes the settings read at launch:
every page the file holds at the default starts at the default read, and
one zoomed at its own level.
`set_settings` takes a change. A new default zoom applies to new pages
only (the brief: "existing pages keep their own"): each web page the
navigator holds that is at the old default, and so holds no level of its
own (`Page::zoom`), is given the old default as its own first, so it stays at
it; a page zoomed keeps its level. A page made after, or a launcher or a
terminal turned into a web page, starts at the new default, and Actual
Size goes to it. Home follows `settings.home` (`can_go_home`).

```rust
impl Ui {
    pub fn start_with(&mut self, settings: Settings) {
        self.settings = settings;
    }

    pub fn set_settings(&mut self, settings: Settings) {
        if settings.zoom != self.settings.zoom {
            let old = self.settings.zoom;
            for p in self.rows.all_mut().flat_map(|r| &mut r.pages).filter(|p| p.kind == Kind::Page) {
                p.zoom.get_or_insert(old);
            }
        }
        self.settings = settings;
    }
}
```

### The Settings window's messages and state

The Settings window's page (`assets/chrome/settings.html`) may say it is
ready, pass on a key that may close the window (`key`, below), a Home
address typed (any text: main checks it, `home_setting`), a default zoom
chosen (one of the levels only: another is dropped as the message is
read, `zoom_step`), an appearance chosen (one of `Appearance`'s three
only, or the message is dropped as it is read), Option as Meta turned on
or off, Show Develop menu turned on or off (`develop`), a Shell typed (any text: main checks it, `settings_shell`), a terminal font family chosen (any text:
main checks it, `font_family_setting`), a terminal font size chosen
(one of `TERMINAL_FONT_SIZES` only: another is dropped as the message
is read, `font_size_step`), Choose… pressed for
the downloads folder (the folder comes from the system's chooser, never
from the page), Check for updates now, and a member of the trust
switch set (`trust`: a member and its setting, each only one of those
this browser has, `Member` and `Link`, or the message is dropped as it
is read), and At launch set (`trust-at-launch`: `as-quit` or
`always-untrusted`, or the message is dropped as it is read). It names nothing else: there is one Settings window, and main
knows it by the view the message came through. Only the Settings
window's view has a bridge for these messages (`wrapper/mod.md`,
"Trusted views"); a web page has none, so no page can fix a member at
its looser form.

```rust
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum SettingsMessage {
    Ready {},
    Key { key: SettingsKey, ctrl: bool, shift: bool, alt: bool, meta: bool },
    Home { address: String },
    Zoom { level: f64 },
    Appearance { appearance: Appearance },
    OptionAsMeta { on: bool },
    Develop { on: bool },
    Shell { path: String },
    TerminalFont { family: String },
    TerminalFontSize { size: u32 },
    ChooseDownloads {},
    CheckLists {},
    Trust { member: Member, link: Link },
    TrustAtLaunch { value: TrustAtLaunch },
}

pub fn parse_settings(raw: &str) -> Option<SettingsMessage> {
    match parse_within(raw, MAX_MESSAGE_BYTES)? {
        SettingsMessage::Zoom { level } => zoom_step(level).map(|level| SettingsMessage::Zoom { level }),
        SettingsMessage::TerminalFontSize { size } => font_size_step(size).map(|size| SettingsMessage::TerminalFontSize { size }),
        message => Some(message),
    }
}
```

The keys that may close the window are Escape and W, which the page
passes on with their modifiers (`key`) and Rust judges
(`closes_settings`, by the system), so the page needs no table of its
own. Each system closes it as its own windows close (Familiarity):

- the system's close key, Close row's (`chord`: ⌘W on the Mac, Ctrl+W on
  Linux), closes it, as ⌘W closes Safari's Settings and Ctrl+W a GNOME
  app's preferences window. On the Mac ⌘W is the menu bar's key, so it
  comes as the Close row command, which closes Settings while the
  Settings window is key (`settings_route`, below), its item enabled then whatever the
  browser's window shows (`with_settings_key`); the page passing ⌘W on
  is a second way, for a key no menu item took;
- Escape closes it on Linux, as GNOME's preferences windows close on
  Escape; on the Mac it doesn't, as Safari's Settings doesn't (a Mac
  window closes on Escape only when it is a dialog with a Cancel). On
  both, the page first puts back a half-typed Home address, as Escape
  ends an edit of the bar's address field.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum SettingsKey {
    Escape,
    W,
}

impl SettingsKey {
    pub fn chord(self, ctrl: bool, shift: bool, alt: bool, meta: bool) -> Chord {
        let key = match self {
            SettingsKey::Escape => Key::Escape,
            SettingsKey::W => Key::Char('w'),
        };
        Chord { key, mods: Mods { ctrl, shift, alt, command: meta } }
    }
}

pub fn closes_settings(system: System, key: Chord) -> bool {
    let escape = Chord { key: Key::Escape, mods: Mods::default() };
    chord(system, Command::CloseRow) == Some(key) || (system == System::Linux && key == escape)
}
```

What the Settings window's page is sent and shows: the settings (the downloads
folder as the folder downloads go to now, the system's when none is
chosen), the zoom's levels for its list, the appearance, whether Option as Meta is shown
(the Mac only), Show Develop menu (`develop`, which the page also
shows the Terminal group by), the Shell, the terminal's font family and the installed
monospace families for its list (`terminal_fonts`, `font_families`;
empty until the window first opens, and read again at each opening,
so a font installed since is offered), the font size and the sizes
for its list, when the block lists last updated (milliseconds since
the Unix epoch, which the page writes in the user's own way, or none
before a first download) and whether a check is under way, and a notice,
with the setting it is about (`home`, `downloads` or `shell`): why what the user
set was refused; whether the window is open (`open`), so that it puts
an unfinished Home address back as it closes, whatever closed it; and
each member of the trust switch with its setting (`trust`, in `MEMBERS`'
order, each a pair of keys), and At launch (`trustAtLaunch`); and the
tab to show (`tab`, `general` or `trust`), given only with the state
sent as a notice's Settings opens the window, at the tab its setting
lives on (`NoticeKind::settings_tab`: At launch and Passwords in
addresses are Trust's), the familiar way to a setting from where it is
mentioned; with any other state none, and the page keeps the tab it
shows (General when the window opens from the menu or ☰, as it is put
back there on closing). The tab is never saved. Every field is a string,
a number, a flag or a list of them, so it always serializes.

```rust
#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SettingsState {
    pub open: bool,
    pub home: String,
    pub downloads: String,
    pub zoom: f64,
    pub zooms: Vec<f64>,
    pub appearance: Appearance,
    pub option_as_meta: bool,
    pub shows_option_as_meta: bool,
    pub develop: bool,
    pub shell: String,
    pub terminal_font: String,
    pub terminal_fonts: Vec<String>,
    pub terminal_font_size: u32,
    pub terminal_font_sizes: Vec<u32>,
    pub lists_updated: Option<f64>,
    pub checking: bool,
    pub notice: String,
    pub notice_for: String,
    pub trust: Vec<(Member, Link)>,
    pub trust_at_launch: TrustAtLaunch,
    pub tab: Option<SettingsTab>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum SettingsTab {
    General,
    Trust,
}
```

A notice's Settings can come before the Settings page has said it is
ready (it loads hidden at launch): a state sent then never reaches it,
and the state sent once it is ready would name no tab. So the tab asked
for waits for the page (`SettingsTabAsk`): `open` gives the tab to send
with the state sent as the window opens, and keeps it, while the page
isn't ready, for `ready` to give with the state sent then, once; any
later opening asks again (the menu's, none, in place of a notice's), and
closing the window drops it, as the page goes back to General then.

```rust
#[derive(Debug, Default)]
pub struct SettingsTabAsk {
    ready: bool,
    waiting: Option<SettingsTab>,
}

impl SettingsTabAsk {
    pub fn open(&mut self, tab: Option<SettingsTab>) -> Option<SettingsTab> {
        self.waiting = if self.ready { None } else { tab };
        tab
    }

    pub fn ready(&mut self) -> Option<SettingsTab> {
        self.ready = true;
        self.waiting.take()
    }

    pub fn close(&mut self) {
        self.waiting = None;
    }
}
```

## The favorites

The favorites (M6 T16, the Human's ruling of 2026-11-24; lanes, M6
T36, the Human's ruling of 2026-11-25) are the pages and lanes the user
starred: a list kept in `favorites.toml` in the data folder, beside
`navigator.toml`, in the user's order (the order starred, until the
user drags one to another place), each page with its address and the
title it had when it was starred. The star that adds and removes a page
is the bar's, at the right of the address field, as Chrome's is; a lane
is added and removed with Add Lane to Favorites. The whole list is the
pane's Favorites tab, where each opens as a new lane (under "The pane's
History and Favorites tabs", below). The launcher shows every favorite,
in this order, a lane as one card: a page opens in the launcher's place,
and opening a lane opens it in the launcher's place too.

A page is starred in untrusted mode too, and the list kept either way:
starring is the user's own act, not a record the browser keeps of what
was visited, as the history is (D167, D168; allowed by the Human's rulings of
2026-11-24, 21:24 to 21:54).

### Which addresses

`favorite_address` is the address a page is starred under, or `None`
where it can't be starred. What can be: a web page's `http:` or
`https:` address and a local file's `file:` one, as every browser
bookmarks them. Not a `data:` or `blob:` address (content a page made,
D147's kind, which can't be opened again from a list as the user's), not
`about:blank` or any other `about:` page, and nothing else a page's view
may show. The address is the URL parser's standard form with its
fragment (`#…`) taken off, so a page and a place in it are one favorite,
the simplest rule people know from how a page is reloaded; nothing else
of it is changed (its query is kept, so two searches are two favorites).
One longer than an address the rows may hold (`MAX_URL`) can't be
starred either. The star's state compares the shown page's address in
this form with the list's, which are kept in it.

```rust
pub fn favorite_address(url: &str) -> Option<String> {
    if url.len() > MAX_URL {
        return None;
    }
    let mut u = Url::parse(url).ok()?;
    if !matches!(u.scheme(), "http" | "https" | "file") {
        return None;
    }
    u.set_fragment(None);
    Some(u.into())
}
```

### The list

A favorite is one page, or a whole lane of two or three (M6 T36, the
Human's ruling of 2026-11-25): the pages of the lane it was made from,
in their order, the first on the left. The star in the bar makes a
favorite of one page, the shown one, as before; Add Lane to Favorites
(`Command::ToggleLaneFavorite`, under "The keys") makes one of the
selected lane, all its pages. Each page of a favorite is its address,
as `favorite_address` writes it, and its title: the page's title when it
was starred (`bounded_title`, as the rows bound one), kept as it was,
even if the page's title changes later: it is the name the user saw as
they starred it. A page with no title yet is kept with none, and the
lists show its address. `Favorite` is one such page, so a one-page
favorite is one `Favorite`, as it was before lanes.

The list is ordered items, as the navigator's is (`Item`): a loose
favorite, or a section. A section has an id (the same form as a row's,
`valid_id`), a name bounded as a title is (`bounded_name`), whether it
is collapsed, and its favorites in order. Two sections may share a name.
`next` is the id counter, above every id the list holds, as the
navigator's is. The launcher lists every favorite in this order, a
lane as one favorite, and names each section (under "The launcher").

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Favorite {
    pub url: String,
    pub title: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct FavSection {
    pub id: String,
    pub name: String,
    pub collapsed: bool,
    pub entries: Vec<Vec<Favorite>>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum FavItem {
    Entry(Vec<Favorite>),
    Section(FavSection),
}

#[derive(Debug)]
pub struct Favorites {
    items: Vec<FavItem>,
    next: Ids,
}

impl PartialEq for Favorites {
    fn eq(&self, other: &Self) -> bool {
        self.items == other.items
    }
}

impl Eq for Favorites {}

impl Default for Favorites {
    fn default() -> Self {
        Favorites { items: Vec::new(), next: Ids(std::rc::Rc::new(std::cell::Cell::new(1))) }
    }
}
```

A favorite is known by its addresses, in order (`same`): a page and a
lane holding it are two favorites, and so are two lanes of the same
pages in another order. The list holds each once.

```rust
fn same(entry: &[Favorite], urls: &[String]) -> bool {
    entry.len() == urls.len() && entry.iter().zip(urls).all(|(f, u)| f.url == *u)
}
```

`entries` is every favorite, in the user's order, a section's where the
section is: what the pane's Favorites tab shows, and what the launcher
walks, lanes included, with the sections named. The star asks `contains`,
whether an address is a one-page favorite.

`contains` says whether an address is a one-page favorite, `add` stars
it at the end of the list, `remove` takes it off, and `toggle` does
whichever of the two it isn't, answering whether it is starred now. Each
takes any address and finds it by its starred form, so a page with a
fragment is its page's favorite; an address that can't be starred is
never in the list, and `add` and `toggle` leave the list as it is for
one (`add` false, `toggle` `None`). An address is a one-page favorite
once: `add` of one there already changes nothing. A lane holding the
page is another favorite, which none of these touch: the star is the
page's.

```rust
impl Favorites {
    pub fn entries(&self) -> Vec<&Vec<Favorite>> {
        self.items
            .iter()
            .flat_map(|item| match item {
                FavItem::Entry(e) => std::slice::from_ref(e),
                FavItem::Section(s) => s.entries.as_slice(),
            })
            .collect()
    }

    pub fn section(&self, id: &str) -> Option<&FavSection> {
        self.items.iter().find_map(|item| match item {
            FavItem::Section(s) if s.id == id => Some(s),
            _ => None,
        })
    }

    pub fn contains(&self, url: &str) -> bool {
        favorite_address(url).is_some_and(|a| self.find(&[a]).is_some())
    }

    pub fn add(&mut self, url: &str, title: &str) -> bool {
        let Some(url) = favorite_address(url) else { return false };
        if self.find(std::slice::from_ref(&url)).is_some() {
            return false;
        }
        self.items.push(FavItem::Entry(vec![Favorite { url, title: bounded_title(title) }]));
        true
    }

    pub fn remove(&mut self, url: &str) -> bool {
        favorite_address(url).is_some_and(|a| self.remove_entry(&[a]))
    }

    pub fn toggle(&mut self, url: &str, title: &str) -> Option<bool> {
        favorite_address(url)?;
        if self.remove(url) {
            Some(false)
        } else {
            Some(self.add(url, title))
        }
    }
}
```

A lane's favorite is toggled whole (`toggle_lane`), given its pages'
addresses and titles in order: two or three, each one that can be
starred, or nothing changes (`None`). It is taken off where the list
holds it, by those addresses in their starred form, and otherwise added
at the end, the titles bounded; the answer is whether it is a favorite
now. `contains_lane` says whether it is.

`find` is the favorite with these addresses, written as the list holds
them, if there is one, loose or in a section; `remove_entry` takes it
off wherever it is (a section it leaves stays, empty if it was the
last), and `move_entry` puts it at place `at` of `section`'s favorites,
or of the list's items when `section` is none: loose favorites and
sections, counted as that list ends up (a place past the end is the
end). An unknown section is refused and the favorite stays. Each
answers whether it changed anything: a favorite the list doesn't hold,
or one already at that place, changes nothing.

```rust
impl Favorites {
    pub fn toggle_lane(&mut self, pages: &[(String, String)]) -> Option<bool> {
        if !(2..=MAX_PAGES).contains(&pages.len()) {
            return None;
        }
        let urls: Vec<String> = pages.iter().map(|(u, _)| favorite_address(u)).collect::<Option<_>>()?;
        if self.remove_entry(&urls) {
            return Some(false);
        }
        let entry = urls.into_iter().zip(pages).map(|(url, (_, title))| Favorite { url, title: bounded_title(title) }).collect();
        self.items.push(FavItem::Entry(entry));
        Some(true)
    }

    pub fn contains_lane(&self, urls: &[String]) -> bool {
        let Some(urls) = urls.iter().map(|u| favorite_address(u)).collect::<Option<Vec<_>>>() else { return false };
        urls.len() >= 2 && self.find(&urls).is_some()
    }

    pub fn find(&self, urls: &[String]) -> Option<&[Favorite]> {
        self.entries().into_iter().find(|e| same(e, urls)).map(Vec::as_slice)
    }

    pub fn remove_entry(&mut self, urls: &[String]) -> bool {
        for item in &mut self.items {
            match item {
                FavItem::Entry(e) if same(e, urls) => {
                    *item = FavItem::Entry(Vec::new());
                }
                FavItem::Section(s) => {
                    let before = s.entries.len();
                    s.entries.retain(|e| !same(e, urls));
                    if s.entries.len() != before {
                        return true;
                    }
                }
                _ => {}
            }
        }
        let before = self.items.len();
        self.items.retain(|item| !matches!(item, FavItem::Entry(e) if e.is_empty()));
        self.items.len() != before
    }

    pub fn move_entry(&mut self, urls: &[String], section: Option<&str>, at: usize) -> bool {
        let Some(dest) = self.dest(section) else { return false };
        let Some(from) = self.place(urls) else { return false };
        let dest = match (&from, dest) {
            (Place::Top(i), Dest::In(s)) if *i < s => Dest::In(s - 1),
            (_, dest) => dest,
        };
        let same_place = match (&from, &dest) {
            (Place::Top(i), Dest::Top) => Some(*i),
            (Place::In(s, i), Dest::In(d)) if s == d => Some(*i),
            _ => None,
        };
        let entry = self.take(from);
        let room = match &dest {
            Dest::Top => self.items.len(),
            Dest::In(s) => match &self.items[*s] {
                FavItem::Section(sec) => sec.entries.len(),
                _ => 0,
            },
        };
        let to = at.min(room);
        match dest {
            Dest::Top => self.items.insert(to, FavItem::Entry(entry)),
            Dest::In(s) => match &mut self.items[s] {
                FavItem::Section(sec) => sec.entries.insert(to, entry),
                _ => unreachable!("dest is a section"),
            },
        }
        Some(to) != same_place
    }
}

enum Place {
    Top(usize),
    In(usize, usize),
}

enum Dest {
    Top,
    In(usize),
}

impl Favorites {
    fn place(&self, urls: &[String]) -> Option<Place> {
        for (i, item) in self.items.iter().enumerate() {
            match item {
                FavItem::Entry(e) if same(e, urls) => return Some(Place::Top(i)),
                FavItem::Section(s) => {
                    if let Some(j) = s.entries.iter().position(|e| same(e, urls)) {
                        return Some(Place::In(i, j));
                    }
                }
                _ => {}
            }
        }
        None
    }

    fn dest(&self, section: Option<&str>) -> Option<Dest> {
        match section {
            None => Some(Dest::Top),
            Some(id) => self.section_index(id).map(Dest::In),
        }
    }

    fn section_index(&self, id: &str) -> Option<usize> {
        self.items.iter().position(|item| matches!(item, FavItem::Section(s) if s.id == id))
    }

    fn take(&mut self, place: Place) -> Vec<Favorite> {
        match place {
            Place::Top(i) => match self.items.remove(i) {
                FavItem::Entry(e) => e,
                FavItem::Section(_) => unreachable!("a favorite's place"),
            },
            Place::In(s, j) => match &mut self.items[s] {
                FavItem::Section(sec) => sec.entries.remove(j),
                FavItem::Entry(_) => unreachable!("a section's place"),
            },
        }
    }
}
```

A Favorites section is made, renamed, collapsed, deleted and moved as an
Open section is (`new_section`, `rename_section`, `set_collapsed`,
`delete_section`, `move_section`), by the same list operations
(`insert_clamped`, `rename_held`, `collapse_held`, `put_children`,
`relocate`). `new_section` puts an empty section
named `name`, bounded as a title is, at place `at` of the list's items
(clamped to the end) and gives its id. `delete_section` takes the
section out and leaves its favorites in its place, as loose favorites,
in their order, collapsed or not. `move_section` puts it at place `to`
of the items after the move, and, unlike the navigator's, answers false
when the place is the one it already occupies. Rename, collapse, delete
and move answer false for an id that isn't one of this list's sections,
and rename and collapse also for the name or state it already has.

```rust
impl Favorites {
    pub fn new_section(&mut self, at: usize, name: &str) -> String {
        let id = self.next.take();
        let section = FavSection { id: id.clone(), name: bounded_name(name), collapsed: false, entries: Vec::new() };
        insert_clamped(&mut self.items, at, FavItem::Section(section));
        id
    }

    pub fn rename_section(&mut self, id: &str, name: &str) -> bool {
        self.section_mut(id).is_some_and(|s| rename_held(&mut s.name, name))
    }

    pub fn set_collapsed(&mut self, id: &str, collapsed: bool) -> bool {
        self.section_mut(id).is_some_and(|s| collapse_held(&mut s.collapsed, collapsed))
    }

    pub fn delete_section(&mut self, id: &str) -> bool {
        let Some(k) = self.section_index(id) else { return false };
        let FavItem::Section(s) = self.items.remove(k) else { unreachable!("found as a section") };
        put_children(&mut self.items, k, s.entries.into_iter().map(FavItem::Entry));
        true
    }

    pub fn move_section(&mut self, id: &str, to: usize) -> bool {
        let Some(k) = self.section_index(id) else { return false };
        relocate(&mut self.items, k, to)
    }

    fn section_mut(&mut self, id: &str) -> Option<&mut FavSection> {
        self.items.iter_mut().find_map(|item| match item {
            FavItem::Section(s) if s.id == id => Some(s),
            _ => None,
        })
    }
}
```

What the pane names a favorite by, in its messages: its addresses, one
to three (`MAX_PAGES`), each in its starred form (`favorite_address`), so
a message can't carry a `javascript:` address, or any other text, into
Rust as one (`favorite_urls`). Whether the list holds it is main's to ask.

```rust
pub fn favorite_urls(urls: &[String]) -> bool {
    (1..=MAX_PAGES).contains(&urls.len()) && urls.iter().all(|u| favorite_address(u).as_deref() == Some(u.as_str()))
}
```

### The file's text

`favorites.toml` is TOML, as the browser's other files are, with its
format's version first (D31's way). Version 3, which is what is written,
is one `[[item]]` table per item of the list, in order, the same shape
`navigator.toml` versions 5 and 6 use for lanes and sections: a loose favorite,
`kind = "favorite"`, or a section, `kind = "section"`. A one-page
favorite is its `url` and `title`, as in version 1; a lane is its pages,
one `[[item.page]]` table each, in order. A section has its `id`, its
`name`, whether it is `collapsed`, and its favorites, none or more, as
one `[[item.favorite]]` table each, in order, shaped as a loose favorite
is but for the `kind`. An empty list is the version alone.

```toml
version = 3

[[item]]
kind = "favorite"
url = "https://docs.example/"
title = "Docs"

[[item]]
kind = "section"
id = "e1"
name = "Work"
collapsed = false

[[item.favorite]]

[[item.favorite.page]]
url = "https://app.example/"
title = "App"

[[item.favorite.page]]
url = "http://localhost:5173/"
title = "Notes"
```

A version-1 file (M6 T16) holds one-page favorites only, each a `url`
and a `title` under `[[favorite]]`, and a version-2 file (M6 T36) the
same with lanes as `[[favorite.page]]`. Both are read as loose favorites,
no sections; the next change writes version 3. A build before version 3
refuses a version-3 file as a format version it doesn't know, and sets
it aside (D31).

```rust
pub const FAVORITES_VERSION: u32 = 3;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct FavoritesText {
    #[serde(rename = "version")]
    _version: u32,
    #[serde(default, rename = "favorite")]
    list: Vec<EntryText>,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct EntryText {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    url: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    title: Option<String>,
    #[serde(default, rename = "page", skip_serializing_if = "Vec::is_empty")]
    pages: Vec<Favorite>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct FavoritesTextV1 {
    #[serde(rename = "version")]
    _version: u32,
    #[serde(default, rename = "favorite")]
    list: Vec<Favorite>,
}

#[derive(Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "lowercase", deny_unknown_fields)]
enum ItemText {
    Favorite(EntryText),
    Section {
        id: String,
        name: String,
        #[serde(default)]
        collapsed: bool,
        #[serde(default, rename = "favorite", skip_serializing_if = "Vec::is_empty")]
        favorites: Vec<EntryText>,
    },
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct FavoritesTextV3 {
    version: u32,
    #[serde(default, rename = "item", skip_serializing_if = "Vec::is_empty")]
    items: Vec<ItemText>,
}

fn entry_text(entry: &[Favorite]) -> EntryText {
    match entry {
        [one] => EntryText { url: Some(one.url.clone()), title: Some(one.title.clone()), pages: Vec::new() },
        pages => EntryText { url: None, title: None, pages: pages.to_vec() },
    }
}

impl Favorites {
    pub fn to_toml(&self) -> String {
        let items = self
            .items
            .iter()
            .map(|item| match item {
                FavItem::Entry(e) => ItemText::Favorite(entry_text(e)),
                FavItem::Section(s) => ItemText::Section {
                    id: s.id.clone(),
                    name: s.name.clone(),
                    collapsed: s.collapsed,
                    favorites: s.entries.iter().map(|e| entry_text(e)).collect(),
                },
            })
            .collect();
        let text = FavoritesTextV3 { version: FAVORITES_VERSION, items };
        toml::to_string(&text).expect("the favorites are strings")
    }
}
```

`from_toml` reads the file whole, as the navigator's is read: it stands or
falls as one. A file that isn't TOML, has a version other than 1, 2 or 3, a
key the format doesn't have, a favorite that is neither one page (a
`url` and a `title`, and no pages) nor a lane (two or three pages, and
no `url` or `title` of its own), a page whose address can't be starred
or isn't in its starred form (one edited by hand to `javascript:`, say,
which the lists would otherwise open as the user's), a favorite in
the list twice, or a section id `valid_id` refuses, is damaged, with the
reason. A section id that repeats one before it, or is empty, gets a new
id (`renew`), as a version-5 or version-6 navigator file does, and a section's name
is bounded. The id counter then starts above every id kept, and a file
whose highest id leaves no room for another (`LAST_ID`) is damaged.

```rust
impl Favorites {
    pub fn from_toml(text: &str) -> Result<Favorites, Damaged> {
        let items = match toml::from_str::<Version>(text).map_err(damaged)?.version {
            1 => toml::from_str::<FavoritesTextV1>(text)
                .map_err(damaged)?
                .list
                .into_iter()
                .map(|f| FavItem::Entry(vec![f]))
                .collect(),
            2 => {
                let file: FavoritesText = toml::from_str(text).map_err(damaged)?;
                file.list.into_iter().map(|e| Ok(FavItem::Entry(entry_of(e)?))).collect::<Result<_, _>>()?
            }
            FAVORITES_VERSION => items_of(toml::from_str::<FavoritesTextV3>(text).map_err(damaged)?.items)?,
            v => return Err(Damaged(format!("format version {v} isn't 1, 2 or {FAVORITES_VERSION}"))),
        };
        let mut favorites = Favorites::from_items(items);
        favorites.check_entries()?;
        favorites.renew_ids()?;
        for item in &mut favorites.items {
            if let FavItem::Section(s) = item {
                s.name = bounded_name(&s.name);
            }
        }
        if favorites.next.0.get() > LAST_ID {
            return Err(Damaged(format!("id e{} leaves no room for a new section", favorites.next.0.get() - 1)));
        }
        Ok(favorites)
    }

    fn from_items(items: Vec<FavItem>) -> Favorites {
        let next = items
            .iter()
            .filter_map(|item| match item {
                FavItem::Section(s) => Some(s.id.as_str()),
                FavItem::Entry(_) => None,
            })
            .filter(|id| valid_id(id))
            .filter_map(|id| id[1..].parse::<u64>().ok())
            .max()
            .map_or(1, |n| n + 1);
        Favorites { items, next: Ids(std::rc::Rc::new(std::cell::Cell::new(next))) }
    }

    fn check_entries(&self) -> Result<(), Damaged> {
        let list = self.entries();
        for (n, entry) in list.iter().enumerate() {
            if let Some(f) = entry.iter().find(|f| favorite_address(&f.url).as_deref() != Some(f.url.as_str())) {
                return Err(Damaged(format!("{} isn't an address that can be a favorite", f.url)));
            }
            let urls: Vec<String> = entry.iter().map(|f| f.url.clone()).collect();
            if list[..n].iter().any(|e| same(e, &urls)) {
                return Err(Damaged(format!("{} is in the list twice", urls.join(" | "))));
            }
        }
        Ok(())
    }

    fn renew_ids(&mut self) -> Result<(), Damaged> {
        let next = self.next.clone();
        let mut seen = std::collections::HashSet::new();
        for item in &mut self.items {
            let FavItem::Section(s) = item else { continue };
            if !s.id.is_empty() && !valid_id(&s.id) {
                return Err(Damaged(format!("bad id {:?}", s.id)));
            }
            renew_blank_or_seen(&mut s.id, &mut seen, &next);
        }
        Ok(())
    }
}

fn items_of(items: Vec<ItemText>) -> Result<Vec<FavItem>, Damaged> {
    items
        .into_iter()
        .map(|item| match item {
            ItemText::Favorite(e) => Ok(FavItem::Entry(entry_of(e)?)),
            ItemText::Section { id, name, collapsed, favorites } => Ok(FavItem::Section(FavSection {
                id,
                name,
                collapsed,
                entries: favorites.into_iter().map(entry_of).collect::<Result<_, _>>()?,
            })),
        })
        .collect()
}

fn entry_of(e: EntryText) -> Result<Vec<Favorite>, Damaged> {
    match (e.url, e.title, e.pages.len()) {
        (Some(url), Some(title), 0) => Ok(vec![Favorite { url, title }]),
        (None, None, 2..=MAX_PAGES) => Ok(e.pages),
        _ => Err(Damaged("a favorite is neither one page nor a lane of two or three".to_string())),
    }
}
```

### Reading and saving the file

`FavoritesFile` is `favorites.toml` in the data folder, read and written
as the navigator's file is (`NavigatorFile`): it holds the folder, or
`None` when saving is off for this run (a damaged file that couldn't be
moved aside, so it is never written over); `saved`, the text as the file
last held it, so an unchanged list is never written; and whether a
failed save has been reported yet.

```rust
pub struct FavoritesFile {
    dir: Option<PathBuf>,
    saved: Option<String>,
    failure_reported: bool,
}

const FAVORITES_FILE: &str = "favorites.toml";
```

`read` reads the list at launch. No file is no favorites, and nothing is
written until one is starred. A file that can't be read or is damaged
(`from_toml`) is set aside as the navigator's is (D31): renamed
`favorites.toml.damaged-<stamp>`, kept whole, the list starts empty, and
the pane says so. If it can't even be moved aside, saving is off.

```rust
impl FavoritesFile {
    pub fn read(dir: &Path) -> (FavoritesFile, Favorites, Option<SetAside>) {
        let file = |saved, saving: bool| FavoritesFile { dir: saving.then(|| dir.to_path_buf()), saved, failure_reported: false };
        let why = match std::fs::read_to_string(dir.join(FAVORITES_FILE)).map(|text| Favorites::from_toml(&text)) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return (file(None, true), Favorites::default(), None),
            Err(e) => e.to_string(),
            Ok(Err(damaged)) => damaged.0,
            Ok(Ok(list)) => return (file(Some(list.to_toml()), true), list, None),
        };
        let aside = set_favorites_aside(dir, &why);
        (file(None, aside.saving), Favorites::default(), Some(aside))
    }
}

fn set_favorites_aside(dir: &Path, why: &str) -> SetAside {
    let kept_name = format!("{FAVORITES_FILE}.damaged-{}", Clock::unix_nanos());
    let kept = dir.join(&kept_name);
    let (notice, saving) = match std::fs::rename(dir.join(FAVORITES_FILE), &kept) {
        Ok(()) => (format!("Your favorites couldn't be read ({why}). The file was kept as {kept_name}, and the list starts empty."), true),
        Err(e) => (
            format!(
                "Your favorites couldn't be read ({why}) or moved aside ({e}): \
                 the list starts empty, and changes won't be saved until the browser restarts."
            ),
            false,
        ),
    };
    SetAside { kept, saving, notice }
}
```

`save` writes the list when it changed, atomically (`write_file`, as the
navigator's file is written). A failure leaves the change in memory, for
this run, and is reported once in the pane; the next save tries again.

```rust
impl FavoritesFile {
    pub fn save(&mut self, favorites: &Favorites) -> Saved {
        let text = favorites.to_toml();
        let Some(dir) = &self.dir else { return Saved::Unchanged };
        if self.saved.as_ref() == Some(&text) {
            return Saved::Unchanged;
        }
        match write_file(dir, FAVORITES_FILE, &text) {
            Ok(()) => {
                self.saved = Some(text);
                Saved::Written
            }
            Err(error) => {
                let notice = (!self.failure_reported).then(|| format!("The favorites couldn't be saved ({error})."));
                self.failure_reported = true;
                Saved::Failed { error, notice }
            }
        }
    }
}
```

### The star and the launcher's list

`Ui::favorites` holds the list, read at launch. What can be a favorite is
one rule (`favorite_of`): a web page, not one an error page is over, whose
address can be starred, with the title it reported at that address
(`title_seen`) or none. `star_target`, `lane_pages` and
`add_page_favorite` all use it, so a drop on the Favorites tab applies
the same rule as the star. The star acts on the focused page
(`star_target`): its address as the navigator holds it (the address its
view last committed or showed, `Navigator::set_url`). Right after a
navigation the page still holds the title of the page before until the
new one reports its own; that title is then none, and the launcher shows
the address. A change of the fragment alone keeps the title (the starred
form is the same). The bar also requires the field to show an address
and no error page (`bar`).

Whether the star applies and whether it is filled are the bar's state
(`ChromeState::starrable`, `starred`, under "The state sent to the
views"), from the same target, while the bar shows an address and no
error page; so the menu item's greying and title are read from the same
state the star shows (`menu_items`). `toggle_favorite` is the star's
click, Add to / Remove from Favorites and ⌘D / Ctrl+D
(`Command::ToggleFavorite`): where the bar last said the star applies,
it stars or unstars the target, and answers the address as starred and
whether it is starred now, or `None` where nothing changed.

```rust
impl Ui {
    fn favorite_of(&self, page: &Page) -> Option<(String, String)> {
        if page.kind != Kind::Page || self.errors.contains_key(&page.id) {
            return None;
        }
        let url = favorite_address(&page.url)?;
        let titled = self.titled.get(&page.id).is_some_and(|at| *at == url);
        Some((url, if titled { page.title.clone() } else { String::new() }))
    }

    fn can_add_page(&self, page: &Page) -> bool {
        self.favorite_of(page).is_some_and(|(url, _)| !self.favorites.contains(&url))
    }

    fn star_target(&self) -> Option<(String, String)> {
        self.favorite_of(self.rows.focused_page()?)
    }

    pub fn title_seen(&mut self, page: &str) {
        match self.rows.page(page).and_then(|p| favorite_address(&p.url)) {
            Some(url) => self.titled.insert(page.to_string(), url),
            None => self.titled.remove(page),
        };
    }

    pub fn toggle_favorite(&mut self) -> Option<(String, bool)> {
        self.last_bar.as_ref().filter(|b| b.starrable)?;
        let (url, title) = self.star_target()?;
        let starred = self.favorites.toggle(&url, &title)?;
        Some((url, starred))
    }
}
```

A lane's favorite (M6 T36) is the selected lane, read the same way
(`lane_target`): every page of it, two or three, each a web page whose
address can be starred, its title as the star's is read; a lane holding
a terminal, the launcher or a page that can't be starred, or a lane of
one, has none, and Add Lane to Favorites is greyed (a lane of one is the
star's). An error page over one of its pages keeps the lane from being a
favorite, the same rule as the star (`favorite_of`). `toggle_lane_favorite`
is Add Lane to / Remove Lane from Favorites (`Command::ToggleLaneFavorite`):
it stars or unstars the lane, and answers its addresses and whether it is
a favorite now, or `None` where there is no lane to star.

`lane_pages` is that read of a lane, whichever row it is, each page by
`favorite_of`. The pane is told it for every row (`can_favorite_lane`,
`lane_starred`), so the lane's menu greys and names its item as the menu
bar's does. It is also told, for every row and every page, whether a
drop of it on the Favorites tab would add a favorite (`can_add_favorite`).

A drop on the Favorites tab (`favorite_drop`) adds and never removes.
`DroppedFavorite::Page` is a page added as the star adds one (a lane of
one adds its page). `DroppedFavorite::Lane` is a lane of two or three
added as Add Lane to Favorites adds one. An id the rows don't hold,
a page or lane already a favorite, or a lane holding a terminal or the
launcher, answers `None`.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum DroppedFavorite {
    Page(String),
    Lane(Vec<String>),
}

impl Ui {
    fn lane_pages(&self, pages: &[Page]) -> Option<Vec<(String, String)>> {
        if !(2..=MAX_PAGES).contains(&pages.len()) {
            return None;
        }
        pages.iter().map(|p| self.favorite_of(p)).collect()
    }

    fn lane_target(&self) -> Option<Vec<(String, String)>> {
        let (s, _) = self.rows.focus_at()?;
        self.lane_pages(&self.rows.row(s).pages)
    }

    fn add_page_favorite(&mut self, page: &Page) -> Option<String> {
        let (url, title) = self.favorite_of(page)?;
        if self.favorites.contains(&url) {
            return None;
        }
        self.favorites.add(&url, &title).then_some(url)
    }

    pub fn favorite_drop(&mut self, id: &str) -> Option<DroppedFavorite> {
        if let Some(page) = self.rows.page(id).cloned() {
            return self.add_page_favorite(&page).map(DroppedFavorite::Page);
        }
        let row = self.rows.rows().into_iter().find(|r| r.id == id)?.clone();
        if row.pages.len() == 1 {
            return self.add_page_favorite(&row.pages[0]).map(DroppedFavorite::Page);
        }
        let pages = self.lane_pages(&row.pages)?;
        let urls: Vec<String> = pages.iter().map(|(u, _)| u.clone()).collect();
        if self.favorites.contains_lane(&urls) {
            return None;
        }
        (self.favorites.toggle_lane(&pages) == Some(true)).then_some(DroppedFavorite::Lane(urls))
    }

    pub fn toggle_lane_favorite(&mut self) -> Option<(Vec<String>, bool)> {
        let pages = self.lane_target()?;
        let starred = self.favorites.toggle_lane(&pages)?;
        Some((pages.into_iter().map(|(u, _)| u).collect(), starred))
    }

    pub fn toggle_lane_favorite_row(&mut self, id: &str) -> Option<(Vec<String>, bool)> {
        let pages = self.rows.rows().into_iter().find(|r| r.id == id).map(|r| r.pages.clone())?;
        let pages = self.lane_pages(&pages)?;
        let starred = self.favorites.toggle_lane(&pages)?;
        Some((pages.into_iter().map(|(u, _)| u).collect(), starred))
    }

    fn lane_starred(&self) -> bool {
        self.lane_target().is_some_and(|p| self.favorites.contains_lane(&p.into_iter().map(|(u, _)| u).collect::<Vec<_>>()))
    }
}
```

`title_seen` is told each title main applies to a page, after the
navigator has it: a title the page's view reported, or the blank main
gives once the page is found to have none or on a commit to another
site (`main.md`, `title_changed`). It notes the page's address then, in
its starred form, as the address the title is for (`titled`), or
forgets it where the address can't be starred.

What a launcher's favorites' controls ask (`favorite_asked`) is done only
for a favorite the list holds. A page is named by its address, a lane by
its addresses in order, as the Favorites tab names a lane
(`tab_asked`): opening answers those addresses (`Asked::Open`), and
removing takes that favorite off (`Asked::Removed`). A page of a lane
is not the lane, and an address not in the list, however well formed,
opens nothing and removes nothing.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Asked {
    Open(Vec<String>),
    Removed,
}

impl Ui {
    pub fn favorite_asked(&mut self, message: &LauncherMessage) -> Option<Asked> {
        match message {
            LauncherMessage::OpenFavorite { url } if self.favorites.contains(url) => Some(Asked::Open(vec![url.clone()])),
            LauncherMessage::OpenLane { urls } if self.favorites.find(urls).is_some() => Some(Asked::Open(urls.clone())),
            LauncherMessage::RemoveFavorite { url } if self.favorites.remove(url) => Some(Asked::Removed),
            LauncherMessage::RemoveLane { urls } if self.favorites.remove_entry(urls) => Some(Asked::Removed),
            _ => None,
        }
    }
}
```

The launcher is sent its state (`LauncherState`) when its page is ready
and whenever the list changes. Its favorites are the Favorites tab's
list with no filter (`favorites_listed`): every favorite, a lane as one
item of its pages, in the list's order, and the sections in that order,
each with `at`, the index in `items` where its favorites start. A
collapsed section is still sent with its favorites, so the launcher can
show every one; it draws no icons (initials stand for pages). It only
shows them: what it may ask is `open-favorite` and
`remove-favorite` for a page, and `open-lane` and `remove-lane` for a
lane (under "The messages from the trusted views").

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct LauncherState {
    pub favorites: PaneFavorites,
}

impl Ui {
    pub fn launcher(&self) -> LauncherState {
        LauncherState { favorites: favorites_listed(&self.favorites, "") }
    }
}
```

## The saved queries

Every filter a table ran is a saved query (W7 task 6): one list for every
table, kept in `queries.toml` in the data folder, beside
`favorites.toml`. A query is its `name` and its `text`; it is named by
its text (the name is there for a later renaming). The list is in order
of use, the most recent last, with no cap; a text is in it once
(`used` moves a query used again to the end). `remove` takes one out
and says where it was, so `restore` can put it back there (Undo); a text
already back in the list (run again since) isn't put in twice.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Query {
    pub name: String,
    pub text: String,
}

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Queries {
    list: Vec<Query>,
}

impl Queries {
    pub fn list(&self) -> &[Query] {
        &self.list
    }

    pub fn used(&mut self, text: &str) {
        let query = match self.list.iter().position(|q| q.text == text) {
            Some(at) => self.list.remove(at),
            None => Query { name: text.to_string(), text: text.to_string() },
        };
        self.list.push(query);
    }

    pub fn remove(&mut self, text: &str) -> Option<(usize, Query)> {
        let at = self.list.iter().position(|q| q.text == text)?;
        Some((at, self.list.remove(at)))
    }

    pub fn restore(&mut self, at: usize, query: Query) -> bool {
        if self.list.iter().any(|q| q.text == query.text) {
            return false;
        }
        self.list.insert(at.min(self.list.len()), query);
        true
    }
}
```

`queries.toml` is TOML with its format's version first, as the
favorites' file is: version 1, one `[[query]]` table per query, oldest
first. An empty list is the version alone.

```toml
version = 1

[[query]]
name = "city = 'Oslo'"
text = "city = 'Oslo'"
```

`from_toml` reads it whole: a file that isn't TOML, has another version
or a key the format doesn't have, a query whose text is blank, or a text
in the list twice, is damaged, with the reason. The reason quotes no
query, so the pane's notice (and a test-hooks build's log of the pane)
never shows one: TOML's own message, which can quote the file, is left
out for the line it found the fault at, and a query is named by its
place in the list ("query 2 is in the list twice"). The favorites'
reasons still quote what they found (a favorite's address).

```rust
pub const QUERIES_VERSION: u32 = 1;

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct QueriesText {
    version: u32,
    #[serde(default, rename = "query", skip_serializing_if = "Vec::is_empty")]
    list: Vec<Query>,
}

impl Queries {
    pub fn to_toml(&self) -> String {
        toml::to_string(&QueriesText { version: QUERIES_VERSION, list: self.list.clone() }).expect("the queries are strings")
    }

    pub fn from_toml(text: &str) -> Result<Queries, Damaged> {
        let unread = |e: toml::de::Error| {
            let line = e.span().map_or(1, |span| text.as_bytes()[..span.start.min(text.len())].iter().filter(|&&b| b == b'\n').count() + 1);
            Damaged(format!("it can't be read as the format, at line {line}"))
        };
        match toml::from_str::<Version>(text).map_err(unread)?.version {
            QUERIES_VERSION => {}
            v => return Err(Damaged(format!("format version {v} isn't {QUERIES_VERSION}"))),
        }
        let list = toml::from_str::<QueriesText>(text).map_err(unread)?.list;
        for (n, q) in list.iter().enumerate() {
            if q.text.trim().is_empty() {
                return Err(Damaged(format!("query {} has no text", n + 1)));
            }
            if list[..n].iter().any(|p| p.text == q.text) {
                return Err(Damaged(format!("query {} is in the list twice", n + 1)));
            }
        }
        Ok(Queries { list })
    }
}
```

`QueriesFile` is `queries.toml`, read and written as `FavoritesFile` is:
no file is no queries; a damaged one is set aside
(`queries.toml.damaged-<stamp>`, kept whole), the list starts empty, and
the pane says so, and if it can't be moved aside saving is off for the
run; a save writes only a changed list, atomically, and a failure is
reported once.

```rust
pub struct QueriesFile {
    dir: Option<PathBuf>,
    saved: Option<String>,
    failure_reported: bool,
}

const QUERIES_FILE: &str = "queries.toml";

impl QueriesFile {
    pub fn read(dir: &Path) -> (QueriesFile, Queries, Option<SetAside>) {
        let file = |saved, saving: bool| QueriesFile { dir: saving.then(|| dir.to_path_buf()), saved, failure_reported: false };
        let why = match std::fs::read_to_string(dir.join(QUERIES_FILE)).map(|text| Queries::from_toml(&text)) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return (file(None, true), Queries::default(), None),
            Err(e) => e.to_string(),
            Ok(Err(damaged)) => damaged.0,
            Ok(Ok(list)) => return (file(Some(list.to_toml()), true), list, None),
        };
        let aside = set_queries_aside(dir, &why);
        (file(None, aside.saving), Queries::default(), Some(aside))
    }

    pub fn save(&mut self, queries: &Queries) -> Saved {
        let text = queries.to_toml();
        let Some(dir) = &self.dir else { return Saved::Unchanged };
        if self.saved.as_ref() == Some(&text) {
            return Saved::Unchanged;
        }
        match write_file(dir, QUERIES_FILE, &text) {
            Ok(()) => {
                self.saved = Some(text);
                Saved::Written
            }
            Err(error) => {
                let notice = (!self.failure_reported).then(|| format!("The saved queries couldn't be saved ({error})."));
                self.failure_reported = true;
                Saved::Failed { error, notice }
            }
        }
    }
}
```

```rust
fn set_queries_aside(dir: &Path, why: &str) -> SetAside {
    let kept_name = format!("{QUERIES_FILE}.damaged-{}", Clock::unix_nanos());
    let kept = dir.join(&kept_name);
    let (notice, saving) = match std::fs::rename(dir.join(QUERIES_FILE), &kept) {
        Ok(()) => (format!("Your saved queries couldn't be read ({why}). The file was kept as {kept_name}, and the list starts empty."), true),
        Err(e) => (
            format!(
                "Your saved queries couldn't be read ({why}) or moved aside ({e}): \
                 the list starts empty, and changes won't be saved until the browser restarts."
            ),
            false,
        ),
    };
    SetAside { kept, saving, notice }
}
```

## The pane's History and Favorites tabs

The pane's three tabs (M6 T36, the Human's ruling of 2026-11-25; `Tab`,
under "The navigator itself") look and work alike, and differ only in
how an item gets there. Open is the navigator. History and Favorites
are complete lists, each with a filter at its top that matches an
item's titles and addresses: History grouped by day, newest first, and
Favorites in the user's order. An item of either is drawn as a lane of
the Open tab is, a pill for each page (`assets/chrome/pane.html`), and a
click on it opens it as a new lane in Open, placed as New places one,
and shows the Open tab (`Navigator::fill`; `main.md`, "Messages from the
pane"): it never replaces an open lane. Each item can be removed; a
favorite can be dragged to another place in its list.

What the pane is sent for them is under "The state sent to the views"
(`PaneHistory`, `PaneFavorites`): only for the tab shown, and the
history's only while the pane is open, so the Open tab's states carry
neither list, and a long history costs nothing until it is looked at.

### A history item

An item of the History tab is an address on a day: the visits to one
address on one day are one item, at the time of the last of them, as
Safari's history lists a page once a day, so a page reloaded ten times
is one line, not ten. Its title is the last visit's that day that has
one. A day is the user's own, in local time: `local_day` is the day a
time falls on, counted from 1 January 1970, given the local time's
offset from UTC then (`offset`, in seconds; main's, from the system's
time zone, `main.md`, `local_offset`, so a change of summer time is
counted where it happens).

`history_items` is every item of the visits, newest first: the visits
taken by time, newest first (a visit later in the file first where two
have the same second), each one an item unless its address already is
one on its day.

```rust
pub fn local_day(at: u64, offset: i64) -> i64 {
    (at as i64 + offset).div_euclid(86_400)
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct HistoryItem<'a> {
    pub url: &'a str,
    pub title: Option<&'a str>,
    pub at: u64,
    pub day: i64,
}

pub fn history_items<'a>(visits: &'a [Visit], offset: &dyn Fn(u64) -> i64) -> Vec<HistoryItem<'a>> {
    let mut order: Vec<(usize, &Visit)> = visits.iter().enumerate().collect();
    order.sort_by(|(i, a), (j, b)| (b.at, j).cmp(&(a.at, i)));
    let mut seen: std::collections::HashMap<(i64, &str), usize> = std::collections::HashMap::new();
    let mut items: Vec<HistoryItem<'a>> = Vec::new();
    for (_, v) in order {
        let day = local_day(v.at, offset(v.at));
        match seen.get(&(day, v.url.as_str())) {
            Some(&i) => {
                if items[i].title.is_none() {
                    items[i].title = v.title.as_deref();
                }
            }
            None => {
                seen.insert((day, v.url.as_str()), items.len());
                items.push(HistoryItem { url: &v.url, title: v.title.as_deref(), at: v.at, day });
            }
        }
    }
    items
}
```

### Days and times

A day's heading is "Today", "Yesterday", or the day in English: its
weekday, its day of the month and its month ("Monday 23 November"),
with the year where it isn't this year's. That is British English's
order; American English writes "Monday, November 23". Mako writes the
one form on both systems, whatever the locale, as it writes the times
(the Agent's choice, flagged). A day after today (the clock set back) is written as
a date. An item's time is the local time of its last visit, to the
minute, on the 24-hour clock ("14:05"): the pane's script can't read a
clock or the user's locale (`tests/no_timers.rs` refuses `new Date` in
our pages), so Rust writes it, in one form on both systems (the Agent's
choice, flagged: a Mac set to the 12-hour clock shows 24-hour times
here).

```rust
const WEEKDAYS: [&str; 7] = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const MONTHS: [&str; 12] =
    ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

pub fn day_label(day: i64, today: i64) -> String {
    match today - day {
        0 => return "Today".to_string(),
        1 => return "Yesterday".to_string(),
        _ => {}
    }
    let (y, m, d) = civil_from_days(day);
    let (this_year, _, _) = civil_from_days(today);
    let weekday = WEEKDAYS[(day + 4).rem_euclid(7) as usize];
    let month = MONTHS[(m - 1) as usize];
    if y == this_year { format!("{weekday} {d} {month}") } else { format!("{weekday} {d} {month} {y}") }
}

pub fn clock_time(at: u64, offset: i64) -> String {
    let s = (at as i64 + offset).rem_euclid(86_400);
    format!("{:02}:{:02}", s / 3_600, s % 3_600 / 60)
}
```

### The filter

The filter is what the user typed in the tab's field, kept for each of
the two tabs (`Ui::set_filter`) until it is changed, not over a
restart. An item matches when each word of it, its words split by white
space, is in the item's titles or addresses, ignoring case, as
Firefox's library and Chrome's history search match (`matches`); an
empty filter matches every item, and so does one of only whitespace
(`unfiltered`). The pane treats that field the same way: it drags when
the text trims to nothing. A favorite lane matches on all its pages'
titles and addresses together.

```rust
fn unfiltered(filter: &str) -> bool {
    filter.trim().is_empty()
}

pub fn matches(filter: &str, texts: &[&str]) -> bool {
    if unfiltered(filter) {
        return true;
    }
    let hay = texts.join("\n").to_lowercase();
    filter.split_whitespace().all(|word| hay.contains(&word.to_lowercase()))
}
```

### Paging a long history

The history is kept whole in memory (`History::visits`) and the pane is
sent at most `history_limit` of its items: `HISTORY_PAGE` at first, and
`HISTORY_PAGE` more each time the user asks for more (`more_history`,
the list's Show more button at its end), so a history of thousands of
visits costs a page's worth of lines in the pane, however long it is.
A new filter starts again at one page. What the pane is sent says
whether there are more (`more`). Working the list out reads every
visit, so its cost grows with the history; it is done only while the
pane is open on its History tab (`main.md`, `push_pane`), and then only
when the visits, the filter, the page or the day change (the list is
kept between: under "The lists sent"). The pane draws only the items
sent.

```rust
pub const HISTORY_PAGE: usize = 100;
```

### What an item shows

Each page of an item is drawn as a pill (`PaneItemPage`): its title, or
its address where it has none; under it, where it is from, as a pill's
detail line is (its host, or "Local file"), and for a history item the
time of its last visit after it ("public.test · 14:05"). It has no
icon, as no pill has (D170).

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneItemPage {
    pub title: String,
    pub detail: String,
}

fn from_where(url: &str) -> String {
    match Url::parse(url) {
        Ok(u) if u.scheme() == "file" => "Local file".to_string(),
        Ok(u) => u.host_str().map_or_else(|| "Empty".to_string(), str::to_string),
        Err(_) => "Empty".to_string(),
    }
}
```

`item_page` is one pill: its title, or its address where it has none,
and its detail.

```rust
fn item_page(url: &str, title: Option<&str>, detail: String) -> PaneItemPage {
    PaneItemPage { title: title.filter(|t| !t.is_empty()).unwrap_or(url).to_string(), detail }
}
```

### The lists sent

`history_pane` is the History tab's state for the visits as they are
now, given the time now and the offset: the filter, the items that
match, up to `history_limit`, by day, each day with its heading, and
whether more match (`more`), and how many items the whole history has
(`total`, so the pane can tell an empty history from a filter that
matches nothing). A history item is named by its address and its day,
which the pane's messages give back (`open-history`, `remove-history`).
`favorites_pane` is the Favorites tab's: the filter, every favorite that
matches, in the list's order, each with its addresses (by which the
pane's messages name it), the id of its section (empty when it is loose)
and a pill for each page; the sections in order, each with `at`, the
index in `items` where its favorites start, as the Open tab's sections
sit in `rows`; and how many favorites there are (`total`, sections not
counted). While a filter is set, a section is sent only when one of its
favorites matches, and it is sent open (`collapsed` false) whatever it
is saved as, so the match is in sight. A section with no match is left
out. With no filter, a collapsed section is sent collapsed, its
favorites still in `items`, as the Open tab sends a collapsed section's
rows.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneVisit {
    pub url: String,
    pub day: i64,
    pub page: PaneItemPage,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneDay {
    pub day: i64,
    pub label: String,
    pub items: Vec<PaneVisit>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneHistory {
    pub filter: String,
    pub days: Vec<PaneDay>,
    pub more: bool,
    pub total: usize,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneFavorite {
    pub urls: Vec<String>,
    pub section: String,
    pub pages: Vec<PaneItemPage>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct PaneFavorites {
    pub filter: String,
    pub items: Vec<PaneFavorite>,
    pub sections: Vec<PaneSection>,
    pub total: usize,
}

impl Ui {
    pub fn history_pane(&self, visits: &[Visit], generation: u64, now: u64, offset: &dyn Fn(u64) -> i64) -> PaneHistory {
        let today = local_day(now, offset(now));
        let key = HistoryKey { generation, filter: self.history_filter.clone(), limit: self.history_limit, today };
        let mut cache = self.history_cache.borrow_mut();
        if cache.as_ref().is_none_or(|(k, _)| *k != key) {
            *cache = Some((key, history_list(visits, &self.history_filter, self.history_limit, today, offset)));
        }
        cache.as_ref().expect("just made").1.clone()
    }

    pub fn favorites_pane(&self) -> PaneFavorites {
        favorites_listed(&self.favorites, &self.favorites_filter)
    }
}
```

`favorites_listed` is that list for a filter: the same items and
sections the Favorites tab is sent (`favorites_pane`), and, with no
filter, the launcher (`Ui::launcher`).

```rust
fn favorites_listed(favorites: &Favorites, filter: &str) -> PaneFavorites {
    let filtering = !unfiltered(filter);
    let mut items = Vec::new();
    let mut sections = Vec::new();
    let mut total = 0;
    let keep = |e: &Vec<Favorite>| {
        let texts: Vec<&str> = e.iter().flat_map(|f| [f.url.as_str(), f.title.as_str()]).collect();
        matches(filter, &texts)
    };
    let card = |e: &Vec<Favorite>, section: &str| PaneFavorite {
        urls: e.iter().map(|f| f.url.clone()).collect(),
        section: section.to_string(),
        pages: e.iter().map(|f| item_page(&f.url, Some(&f.title), from_where(&f.url))).collect(),
    };
    for item in &favorites.items {
        match item {
            FavItem::Entry(e) => {
                total += 1;
                if keep(e) {
                    items.push(card(e, ""));
                }
            }
            FavItem::Section(s) => {
                let matched: Vec<&Vec<Favorite>> = s.entries.iter().filter(|e| keep(e)).collect();
                total += s.entries.len();
                if filtering && matched.is_empty() {
                    continue;
                }
                sections.push(PaneSection {
                    id: s.id.clone(),
                    name: s.name.clone(),
                    collapsed: !filtering && s.collapsed,
                    at: items.len(),
                });
                let shown = if filtering { matched } else { s.entries.iter().collect() };
                items.extend(shown.into_iter().map(|e| card(e, &s.id)));
            }
        }
    }
    PaneFavorites { filter: filter.to_string(), items, sections, total }
}
```

The list is worked out from the visits once and kept (`history_cache`,
`HistoryKey`), and worked out again only when what it is made from
changes: the visits (the history's `generation`, which every visit
written, removal and clearing moves on), the filter, how many items are
asked for, or the day (a day's heading is "Today" until midnight). A
state sent for anything else (a title, a selection) takes the list
kept (`history_pane`, above). The offset is taken as the
same throughout a run; a change of the system's time zone while it runs
shows in the list's times and days only once the visits or the filter
change (the Agent's choice, flagged).

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct HistoryKey {
    generation: u64,
    filter: String,
    limit: usize,
    today: i64,
}

fn history_list(visits: &[Visit], filter: &str, limit: usize, today: i64, offset: &dyn Fn(u64) -> i64) -> PaneHistory {
    let items = history_items(visits, offset);
    let total = items.len();
    let mut shown = items.into_iter().filter(|i| matches(filter, &[i.url, i.title.unwrap_or("")]));
    let page: Vec<HistoryItem> = shown.by_ref().take(limit).collect();
    let more = shown.next().is_some();
    let mut days: Vec<PaneDay> = Vec::new();
    for i in page {
        let detail = format!("{} · {}", from_where(i.url), clock_time(i.at, offset(i.at)));
        let visit = PaneVisit { url: i.url.to_string(), day: i.day, page: item_page(i.url, i.title, detail) };
        match days.last_mut() {
            Some(d) if d.day == i.day => d.items.push(visit),
            _ => days.push(PaneDay { day: i.day, label: day_label(i.day, today), items: vec![visit] }),
        }
    }
    PaneHistory { filter: filter.to_string(), days, more, total }
}
```

### What the tabs' items ask

What a History or Favorites item's controls ask (`tab_asked`) is done
only for an item its list holds, as a launcher's favorite is
(`favorite_asked`): `open-history` answers the address to open
(`TabAsked::Open`) only if a visit to it is in the history (`visits`),
and `open-favorite` the favorite's addresses only if the list holds it;
`remove-favorite` takes off a favorite the list holds, and
`move-favorite` moves one, answering `Changed`. A favorite is moved only
while the Favorites tab's filter is no filter (`unfiltered`: empty
after trimming, the same rule the lists use, so a field of only spaces
is the whole list). A filtered list's places aren't the list's, so the
drop of one would put the favorite elsewhere than it was shown. The
pane doesn't drag a filtered list, and Rust refuses one all the same
(`Nothing`). A section the message names and this list doesn't hold
refuses the move too. Anything else, an item not in its list among it,
asks for `Nothing`. A history item's removal is the history's
(`History::remove`), which changes nothing for an item it doesn't hold.

The Favorites tab's section messages (`favorites_section`) are the same
ones the Open list sends, and they act only on this list: an id it
doesn't hold changes nothing, and a move of a section is refused while
the filter is set, as a favorite's move is. Main calls this for a
message whose list is favorites, and the Open list's methods for one
whose list is open, whichever tab is shown. The pages a History or
Favorites drop may add (`added_pages`, D218) are the favorite the list
holds for these addresses, titles included, or the one history visit of
a single address. Anything else is not an item of either list, and adds
no lane.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum TabAsked {
    Open(Vec<String>),
    Changed,
    Nothing,
}

impl Ui {
    pub fn added_pages(&self, urls: &[String], visits: &[Visit]) -> Option<Vec<(String, String)>> {
        if let Some(fav) = self.favorites.find(urls) {
            return Some(fav.iter().map(|f| (f.url.clone(), f.title.clone())).collect());
        }
        if urls.len() == 1 {
            let visit = visits.iter().filter(|v| v.url == urls[0]).max_by_key(|v| v.at)?;
            return Some(vec![(visit.url.clone(), visit.title.clone().unwrap_or_default())]);
        }
        None
    }

    pub fn tab_asked(&mut self, message: &PaneMessage, visits: &[Visit]) -> TabAsked {
        match message {
            PaneMessage::OpenHistory { url } if visits.iter().any(|v| v.url == *url) => TabAsked::Open(vec![url.clone()]),
            PaneMessage::OpenFavorite { urls } if self.favorites.find(urls).is_some() => TabAsked::Open(urls.clone()),
            PaneMessage::RemoveFavorite { urls } if self.favorites.remove_entry(urls) => TabAsked::Changed,
            PaneMessage::MoveFavorite { urls, section, at }
                if unfiltered(&self.favorites_filter) && self.favorites.move_entry(urls, section.as_deref(), *at) =>
            {
                TabAsked::Changed
            }
            _ => TabAsked::Nothing,
        }
    }

    pub fn favorites_section(&mut self, message: &PaneMessage) -> bool {
        if !unfiltered(&self.favorites_filter) && matches!(message, PaneMessage::MoveSection { .. }) {
            return false;
        }
        match message {
            PaneMessage::RenameSection { section, name, .. } => self.favorites.rename_section(section, name),
            PaneMessage::DeleteSection { section, .. } => self.favorites.delete_section(section),
            PaneMessage::CollapseSection { section, collapsed, .. } => self.favorites.set_collapsed(section, *collapsed),
            PaneMessage::MoveSection { section, at, .. } => self.favorites.move_section(section, *at),
            _ => false,
        }
    }
}
```

`set_filter` keeps what the user typed in the History or the Favorites
tab's field, spaces included, and says whether it changed; the Open tab
has none. Whether that text filters is `unfiltered`, for a move and for
either list: empty after trimming is no filter. A new history filter
starts the list again at one page. `more_history` asks for one more
page of it.

```rust
impl Ui {
    pub fn set_filter(&mut self, tab: Tab, text: &str) -> bool {
        let filter = match tab {
            Tab::Open => return false,
            Tab::History => &mut self.history_filter,
            Tab::Favorites => &mut self.favorites_filter,
        };
        if filter == text {
            return false;
        }
        *filter = text.to_string();
        if tab == Tab::History {
            self.history_limit = HISTORY_PAGE;
        }
        true
    }

    pub fn more_history(&mut self) {
        self.history_limit += HISTORY_PAGE;
    }
}
```

### Open as Table

A JSON file opens by the best guess of what the user wants, and the user
can switch it either way (the Human, 2026-12-19; `grid.md`, "Which
addresses"): a list of records, or an object whose one key holds one,
in the grid, anything else as text in
WebKit's own view. The page's choice is a mark (`JsonView`) holding the
page's address, which holds only while the page's address is that one,
so a page the user takes elsewhere has its next JSON file guessed again:

- none: the page hasn't been opened through `open` at this address yet
  (or is shown as text by a link WebKit followed in its view);
- guessed (`Table { guess: true }`): `guess_table` marks an unmarked
  JSON page as main builds it in the grid, and `guesses` asks the
  reader to guess; `guessed_text` turns the guess into text when the
  reader says the file isn't a list of records, and only while the page
  is still the guess;
- a table asked for (`Table { guess: false }`, with a key once one is
  chosen): Open as Table (`open_as_table`, on a JSON page not in the
  grid), and Open "key" as a table on the grid's not-table page
  (`open_key_as_table`, only on a page in the grid), whose key is read
  back for its reader (`table_key`);
- text: Open as Text (`open_as_text`, on a JSON page in the grid, the
  grid's not-table page's Open as text among them), or the guess.

`shows_as_table` is whether the page is in the grid: guessed, or asked
for. Each of these says whether it changed anything. `not_as_table`
drops the mark, for an address typed or dropped on the bar, which is
guessed as it would be anywhere. Open as Table comes from the View menu
(`Command::OpenAsTable`, titled Open as Text while the focused page is
in the grid, as Add to Favorites becomes Remove from Favorites) and the
text page's right-click menu (`wrapper/mod.md`, `ViewEvent::OpenAsTable`);
Open as Text from that View item and, on Linux, the JSON grid's
right-click menu (`ViewEvent::OpenAsText`). One View item, not two: a
second made Linux's ☰ View submenu taller than the smallest window
allows (`each_level_of_the_menu_fits_unscrolled`).

The mark is this run's alone: nothing of it is saved. The navigator saves
the page as any web page, at its `file:` address, so a relaunch guesses
it again: a list of records is a table again, and a switch either way is
lost. Keeping a switch across a relaunch would need the saved file to
say so, which the Human ruled out (2026-12-04 20:15, D232: no saved
`view` field, no marker in the address).

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum JsonView {
    Table { key: Option<String>, guess: bool },
    Text,
}

impl Ui {
    fn json_view(&self, page: &Page) -> Option<&JsonView> {
        if page.kind != Kind::Page || !crate::grid::is_json(&page.url) {
            return None;
        }
        self.as_table.get(&page.id).filter(|(at, _)| at == &page.url).map(|(_, view)| view)
    }

    fn mark(&mut self, id: &str, view: JsonView) {
        if let Some(url) = self.rows.page(id).map(|p| p.url.clone()) {
            self.as_table.insert(id.to_string(), (url, view));
        }
    }

    pub fn guess_table(&mut self, id: &str) -> bool {
        let Some(page) = self.rows.page(id) else { return false };
        if page.kind != Kind::Page || !crate::grid::is_json(&page.url) || self.json_view(page).is_some() {
            return false;
        }
        self.mark(id, JsonView::Table { key: None, guess: true });
        true
    }

    pub fn guesses(&self, id: &str) -> bool {
        self.rows.page(id).and_then(|p| self.json_view(p)).is_some_and(|v| matches!(v, JsonView::Table { guess: true, .. }))
    }

    pub fn guessed_text(&mut self, id: &str) -> bool {
        if !self.guesses(id) {
            return false;
        }
        self.mark(id, JsonView::Text);
        true
    }

    pub fn open_as_table(&mut self, id: &str) -> bool {
        let Some(page) = self.rows.page(id) else { return false };
        if page.kind != Kind::Page || !crate::grid::is_json(&page.url) || self.shows_as_table(page) {
            return false;
        }
        self.mark(id, JsonView::Table { key: None, guess: false });
        true
    }

    pub fn open_as_text(&mut self, id: &str) -> bool {
        if !self.rows.page(id).is_some_and(|page| self.shows_as_table(page)) {
            return false;
        }
        self.mark(id, JsonView::Text);
        true
    }

    pub fn shows_as_table(&self, page: &Page) -> bool {
        matches!(self.json_view(page), Some(JsonView::Table { .. }))
    }

    pub fn open_key_as_table(&mut self, id: &str, key: &str) -> bool {
        if !self.rows.page(id).is_some_and(|page| self.shows_as_table(page)) {
            return false;
        }
        self.mark(id, JsonView::Table { key: Some(key.to_string()), guess: false });
        true
    }

    pub fn table_key(&self, id: &str) -> Option<String> {
        match self.rows.page(id).and_then(|p| self.json_view(p)) {
            Some(JsonView::Table { key, .. }) => key.clone(),
            _ => None,
        }
    }

    pub fn not_as_table(&mut self, id: &str) {
        self.as_table.remove(id);
    }
}
```

## The keys

The browser's keys (D166) and, on the Mac, the menu items that carry them
(D180). This section is the pure part: which command a key is on each
system, which keys a web page may never take, the keys that leave a
terminal on Linux, where a key goes by what
holds the keyboard, which clicks open a link behind, and the Mac's menus
with what each item says and whether it applies. Main acts on a command
(`main.md`, "The browser's commands"); the platform reads the keys
(`linux.md`, "The keys") or builds the menus (`macos.md`, "The menu bar").

Find, zoom and print (T5, D139) are commands like the others, with
their keys and items; what they do is under "Find, zoom and printing",
below. T9 adds the menus' other items the same way: Clear Browsing
Data… and Keyboard Shortcuts (part a), each a `Command` with an item and
no key, and Settings… (part b). Linux shows the same items in its ☰
menu (D180), in a view of the browser's own ("The ☰ menu and the panels",
below).

### The commands

Each of the browser's commands: every one that has a key, and the menus'
items that open a panel and have none (Clear Browsing Data… and Keyboard
Shortcuts, D180, as Safari and Chrome give them none). Its `name` is how
the test log names it, the Mac's menu item's id and the ☰ menu's, which
`from_name` reads back; `ALL` lists them, in the menus' order.

The File menu's New Document and Open File… (D290), and the Develop
menu's (D289): Show Web Inspector, Show JavaScript Console and Show
Page Source, Empty Caches, Disable Caches (a check-mark item), User
Agent (a submenu of seven, one checked, `UserAgent`: the same list on
every system) and Open Terminal. The Develop menu's are
`Command::develop`: in the menus only while Show Develop menu is on
(`Settings::develop`, under "The menus"). New Document, Open File… and
Open Terminal are built, and the inspector items, the caches' and the
User Agent's act as `main.md`'s "The Develop menu" says; only Disable
Caches on the Mac isn't built: it reaches a stub of main's, which logs
and does nothing (`main.md`, "The browser's commands").

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum UserAgent {
    Default,
    SafariMac,
    SafariIphone,
    SafariIpad,
    Chrome,
    Edge,
    Firefox,
}

impl UserAgent {
    pub const ALL: [UserAgent; 7] = [
        UserAgent::Default,
        UserAgent::SafariMac,
        UserAgent::SafariIphone,
        UserAgent::SafariIpad,
        UserAgent::Chrome,
        UserAgent::Edge,
        UserAgent::Firefox,
    ];

    pub fn title(self) -> &'static str {
        match self {
            UserAgent::Default => "Default",
            UserAgent::SafariMac => "Safari for Mac",
            UserAgent::SafariIphone => "Safari for iPhone",
            UserAgent::SafariIpad => "Safari for iPad",
            UserAgent::Chrome => "Chrome",
            UserAgent::Edge => "Edge",
            UserAgent::Firefox => "Firefox",
        }
    }
}
```

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Command {
    NewRow,
    ReopenClosedRow,
    OpenAddress,
    CloseRow,
    ToggleRows,
    ShowDownloads,
    Reload,
    Stop,
    Back,
    Forward,
    Home,
    NextRow,
    PreviousRow,
    Print,
    Find,
    FindNext,
    FindPrevious,
    UseSelectionForFind,
    ZoomIn,
    ZoomOut,
    ActualSize,
    ClearBrowsingData,
    KeyboardShortcuts,
    Settings,
    ToggleFavorite,
    ShowHistory,
    ShowFavorites,
    ToggleLaneFavorite,
    TogglePreview,
    SaveAs,
    OpenAsTable,
    Quit,
    NewDocument,
    OpenFile,
    ShowWebInspector,
    ShowJavaScriptConsole,
    ShowPageSource,
    EmptyCaches,
    DisableCaches,
    UserAgent(UserAgent),
    OpenTerminal,
}

impl Command {
    pub const ALL: [Command; 47] = [
        Command::Settings,
        Command::Quit,
        Command::NewRow,
        Command::NewDocument,
        Command::ReopenClosedRow,
        Command::OpenFile,
        Command::OpenAddress,
        Command::CloseRow,
        Command::SaveAs,
        Command::Print,
        Command::Find,
        Command::FindNext,
        Command::FindPrevious,
        Command::UseSelectionForFind,
        Command::ToggleRows,
        Command::ShowDownloads,
        Command::Reload,
        Command::Stop,
        Command::ZoomIn,
        Command::ZoomOut,
        Command::ActualSize,
        Command::TogglePreview,
        Command::OpenAsTable,
        Command::Back,
        Command::Forward,
        Command::Home,
        Command::ShowHistory,
        Command::ShowFavorites,
        Command::ToggleFavorite,
        Command::ToggleLaneFavorite,
        Command::ClearBrowsingData,
        Command::ShowWebInspector,
        Command::ShowJavaScriptConsole,
        Command::ShowPageSource,
        Command::EmptyCaches,
        Command::DisableCaches,
        Command::UserAgent(UserAgent::Default),
        Command::UserAgent(UserAgent::SafariMac),
        Command::UserAgent(UserAgent::SafariIphone),
        Command::UserAgent(UserAgent::SafariIpad),
        Command::UserAgent(UserAgent::Chrome),
        Command::UserAgent(UserAgent::Edge),
        Command::UserAgent(UserAgent::Firefox),
        Command::OpenTerminal,
        Command::NextRow,
        Command::PreviousRow,
        Command::KeyboardShortcuts,
    ];

    pub fn name(self) -> &'static str {
        match self {
            Command::NewRow => "new-row",
            Command::ReopenClosedRow => "reopen-closed-row",
            Command::OpenAddress => "open-address",
            Command::CloseRow => "close-row",
            Command::ToggleRows => "toggle-rows",
            Command::ShowDownloads => "show-downloads",
            Command::Reload => "reload",
            Command::Stop => "stop",
            Command::Back => "back",
            Command::Forward => "forward",
            Command::Home => "home",
            Command::NextRow => "next-row",
            Command::PreviousRow => "previous-row",
            Command::Print => "print",
            Command::Find => "find",
            Command::FindNext => "find-next",
            Command::FindPrevious => "find-previous",
            Command::UseSelectionForFind => "use-selection-for-find",
            Command::ZoomIn => "zoom-in",
            Command::ZoomOut => "zoom-out",
            Command::ActualSize => "actual-size",
            Command::ClearBrowsingData => "clear-browsing-data",
            Command::KeyboardShortcuts => "keyboard-shortcuts",
            Command::Settings => "settings",
            Command::ToggleFavorite => "toggle-favorite",
            Command::ShowHistory => "show-history",
            Command::ShowFavorites => "show-favorites",
            Command::ToggleLaneFavorite => "toggle-lane-favorite",
            Command::TogglePreview => "toggle-preview",
            Command::SaveAs => "save-as",
            Command::OpenAsTable => "open-as-table",
            Command::Quit => "quit",
            Command::NewDocument => "new-document",
            Command::OpenFile => "open-file",
            Command::ShowWebInspector => "show-web-inspector",
            Command::ShowJavaScriptConsole => "show-javascript-console",
            Command::ShowPageSource => "show-page-source",
            Command::EmptyCaches => "empty-caches",
            Command::DisableCaches => "disable-caches",
            Command::UserAgent(UserAgent::Default) => "user-agent-default",
            Command::UserAgent(UserAgent::SafariMac) => "user-agent-safari-mac",
            Command::UserAgent(UserAgent::SafariIphone) => "user-agent-safari-iphone",
            Command::UserAgent(UserAgent::SafariIpad) => "user-agent-safari-ipad",
            Command::UserAgent(UserAgent::Chrome) => "user-agent-chrome",
            Command::UserAgent(UserAgent::Edge) => "user-agent-edge",
            Command::UserAgent(UserAgent::Firefox) => "user-agent-firefox",
            Command::OpenTerminal => "open-terminal",
        }
    }

    pub fn from_name(name: &str) -> Option<Command> {
        Command::ALL.into_iter().find(|c| c.name() == name)
    }

    pub fn develop(self) -> bool {
        matches!(
            self,
            Command::ShowWebInspector
                | Command::ShowJavaScriptConsole
                | Command::ShowPageSource
                | Command::EmptyCaches
                | Command::DisableCaches
                | Command::UserAgent(_)
                | Command::OpenTerminal
        )
    }

    pub fn inspects(self) -> bool {
        matches!(self, Command::ShowWebInspector | Command::ShowJavaScriptConsole | Command::ShowPageSource)
    }

    pub fn for_web_pages(self) -> bool {
        self.inspects() || matches!(self, Command::UserAgent(_))
    }

    pub fn marked(self) -> bool {
        matches!(self, Command::DisableCaches | Command::UserAgent(_))
    }
}
```

`inspects` names the three that open the engine's own tools on a page:
they are for web pages only, never one of Mako's own views (D220, D7).
`for_web_pages` names the Develop items that act on the active web page
only: the inspector items and the User Agent's seven (a page's agent is
a web page's, D295).
`marked` names the items that carry a mark, checked or not: Disable
Caches, and the User Agent's, the one in use checked.

A web page may take any key but the ones browsers keep for themselves
(D166). The set is Chrome's: its `IsReservedCommandOrKey`
(`chrome/browser/ui/browser_command_controller.cc` in Chromium, checked
2026-11-23 at revision 029c2f4 and against its unit tests on `main`)
reserves new tab, close tab, reopen closed tab, next and previous tab,
new window, new private window, close window and quit, and nothing else:
not reload, back, forward, find or the address bar, which a page takes
first. Mako has no windows, so its set is the first five and quit
(W5 task 11: on Linux a page can't take Ctrl+Q, as it can't in Firefox
there); find, zoom and print aren't in it, and a page
takes their keys first, as in Chrome. Safari publishes no such list; WebKit's discussion
of it (bug 13031) has pages overriding most ⌘ keys but ⌘W and ⌘Q. On
the Mac the question doesn't arise as built: the menu takes every one of
these keys before the page (below).

```rust
impl Command {
    pub fn reserved(self) -> bool {
        matches!(
            self,
            Command::NewRow | Command::CloseRow | Command::ReopenClosedRow | Command::NextRow | Command::PreviousRow | Command::Quit
        )
    }
}
```

### Keys

A key is a `Key` with its modifiers (`Mods`), a `Chord`. A `Key::Char` is
a lower-case letter, or the character a key types without Shift (`[`,
`]`, `.`), so Shift is a modifier like the others; the named keys are the
ones the commands use. `command` in `Mods` is ⌘ on the Mac and Super on
Linux; `alt` is Alt, or Option on the Mac.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum System {
    Linux,
    Mac,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Key {
    Char(char),
    Tab,
    Escape,
    Left,
    Right,
    Home,
    PageUp,
    PageDown,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub struct Mods {
    pub ctrl: bool,
    pub shift: bool,
    pub alt: bool,
    pub command: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Chord {
    pub key: Key,
    pub mods: Mods,
}
```

`SYSTEM` is the system this build is for.

```rust
pub const SYSTEM: System = if cfg!(target_os = "macos") { System::Mac } else { System::Linux };
```

`chord` is a command's key. On the Mac, D180's: ⌘ with the letter, as
Safari has them (⌘T, ⇧⌘T, ⌘L, ⌘W, ⌘R, ⌘. for Stop, ⌘[ and ⌘] for Back
and Forward), ⇧⌘L for the rows pane (Safari's sidebar), ⌥⌘L for the
downloads (Safari's), ⇧⌘H for Home (Safari's), and ⇧⌘] and ⇧⌘[ for
the next and previous row (Safari's, Chrome's and Terminal's for their
tabs; the Human's ruling of 2026-11-25), with ⌃Tab and ⌃⇧Tab beside
them (`second_key`, below). On Linux, the browsers' own
there (G16): Ctrl for ⌘ (Ctrl+T, Ctrl+Shift+T, Ctrl+L, Ctrl+W, Ctrl+R,
Ctrl+Shift+L), Ctrl+Tab and Ctrl+Shift+Tab, Escape for Stop, Alt+Left and
Alt+Right for Back and Forward, Alt+Home for Home (Firefox's), and
Ctrl+J for the downloads (Chrome's). T5's are Safari's on the Mac (⌘P,
⌘F, ⌘G and ⇧⌘G, ⌘E for Use Selection for Find, ⌘= for Zoom In, which
Safari's menu shows as ⌘+, ⌘- and ⌘0) and Chrome's and Firefox's on
Linux (Ctrl+P, Ctrl+F, Ctrl+G and Ctrl+Shift+G, Ctrl+=, Ctrl+- and
Ctrl+0). No Linux browser has a key for Use selection for find, so it
has none there (`None`); nor do Clear Browsing Data… and Keyboard
Shortcuts, on either system. Settings… (T9b) is ⌘, on the Mac, every Mac
app's, and Ctrl+, on Linux, where browsers agree on none (Chrome has no
key for it; Firefox none either), so the Mac's is carried over. Quit
(W5 tasks 10 and 11) is ⌘Q on the Mac, every Mac app's, and Ctrl+Q on
Linux, Firefox's and GNOME's apps' (Chrome there has Ctrl+Shift+Q); no
other command has Q. In a terminal on Linux Ctrl+Q stays the terminal's,
as every key but the way out does. Add to /
Remove from Favorites (M6 T16) is ⌘D on the Mac and Ctrl+D on Linux,
Safari's, Chrome's and Firefox's bookmark key; no other command has D.
In a terminal Ctrl+D is the shell's end of input, and stays the
terminal's: on Linux a terminal keeps every key but its way out
(`route`, `second_key`), and on the Mac only ⌘ keys are Mako's. M6 T36's
three: Show History is ⌘Y on the Mac (Safari's) and Ctrl+H on Linux
(Firefox's and Chrome's); Show Favorites is ⌥⌘B on the Mac (Safari's
Show Bookmarks, beside its ⌘Y) and Ctrl+B on Linux (Firefox's
bookmarks sidebar, the form the tab takes; Chrome there has none for
its bookmarks but its manager's Ctrl+Shift+O); Add Lane to Favorites is
⇧⌘D and Ctrl+Shift+D, Chrome's and Firefox's Bookmark All Tabs, beside
the star's ⌘D. No other command has Y or B, nor D with Shift. W5's
Edit/Preview toggle on a Markdown page is ⇧⌘P on the Mac and
Ctrl+Shift+P on Linux, GitHub's key for its own Edit/Preview toggle
(the Human, 2026-12-05, by D166: the habits of the active viewer's
users); no other command has P with Shift (Print is P without it).
W5's Save As… of a Markdown page's text (task 3, D226) is ⌘S and
Ctrl+S, the Save key everywhere, since Mako's one way to save is Save
As; no other command has S. In a
terminal on Linux Ctrl+H is the shell's erase and stays the
terminal's, as every key but the way out does.

The Develop menu's keys (D289) are Safari's on the Mac and Chrome's on
Linux, where each has one: Show Web Inspector ⌥⌘I and Ctrl+Shift+I,
Show JavaScript Console ⌥⌘C and Ctrl+Shift+J, Show Page Source ⌥⌘U and
Ctrl+U, Empty Caches ⌥⌘E on the Mac (Chrome has no key for it, so
Linux has none). Open Terminal is ⌥⌘T beside them on the Mac, and
Ctrl+Shift+`` ` `` on Linux, VS Code's key for a new terminal: the key
left of 1, by its place, whatever the layout types there with Shift
(`linux.md`, `chord_of`, as D166 maps commands by physical key). Open File… (D290) is ⌘O and Ctrl+O,
every browser's. Disable Caches, the User Agent's items and New
Document have none (⌘N and Ctrl+N stay New Window's in every browser,
and Mako has no windows: D166 leaves them unused). Each key was checked
free here: no other command has I, C, U, E or T with ⌥⌘, nor O with ⌘
alone or Ctrl alone, nor I, J or `` ` `` with Ctrl+Shift, nor U with Ctrl
alone; none of them is in the reserved set (`Command::reserved`, which
is unchanged), so a page takes Ctrl+Shift+I, Ctrl+Shift+J, Ctrl+U and
Ctrl+O first on Linux, as in Chrome. That these are Safari's and
Chrome's keys is from knowledge, not checked against either browser
here; ⌥⌘T is no key of Safari's that is known here.

`command` is the command a key is, if any:
exactly that key and those modifiers, or the command's second key
(`second_key`, below); and on Linux Ctrl with `+` too, with or
without Shift, as Zoom In: Chrome and Firefox take Ctrl++ there, which
is Ctrl+Shift+= on a US keyboard, the keypad's `+`, or a key of its own
on other layouts.

```rust
pub fn chord(system: System, command: Command) -> Option<Chord> {
    let mods = |ctrl, shift, alt, cmd| Mods { ctrl, shift, alt, command: cmd };
    let (mac, linux) = (system == System::Mac, system == System::Linux);
    let accel = |shift| mods(linux, shift, false, mac);
    let (key, mods) = match command {
        Command::NewRow => (Key::Char('t'), accel(false)),
        Command::ReopenClosedRow => (Key::Char('t'), accel(true)),
        Command::OpenAddress => (Key::Char('l'), accel(false)),
        Command::CloseRow => (Key::Char('w'), accel(false)),
        Command::ToggleRows => (Key::Char('l'), accel(true)),
        Command::ShowDownloads if mac => (Key::Char('l'), mods(false, false, true, true)),
        Command::ShowDownloads => (Key::Char('j'), accel(false)),
        Command::Reload => (Key::Char('r'), accel(false)),
        Command::Stop if mac => (Key::Char('.'), accel(false)),
        Command::Stop => (Key::Escape, Mods::default()),
        Command::Back if mac => (Key::Char('['), accel(false)),
        Command::Back => (Key::Left, mods(false, false, true, false)),
        Command::Forward if mac => (Key::Char(']'), accel(false)),
        Command::Forward => (Key::Right, mods(false, false, true, false)),
        Command::Home if mac => (Key::Char('h'), accel(true)),
        Command::Home => (Key::Home, mods(false, false, true, false)),
        Command::NextRow if mac => (Key::Char(']'), accel(true)),
        Command::NextRow => (Key::Tab, mods(true, false, false, false)),
        Command::PreviousRow if mac => (Key::Char('['), accel(true)),
        Command::PreviousRow => (Key::Tab, mods(true, true, false, false)),
        Command::Print => (Key::Char('p'), accel(false)),
        Command::Find => (Key::Char('f'), accel(false)),
        Command::FindNext => (Key::Char('g'), accel(false)),
        Command::FindPrevious => (Key::Char('g'), accel(true)),
        Command::UseSelectionForFind if mac => (Key::Char('e'), accel(false)),
        Command::UseSelectionForFind
        | Command::ClearBrowsingData
        | Command::KeyboardShortcuts
        | Command::OpenAsTable
        | Command::NewDocument
        | Command::DisableCaches
        | Command::UserAgent(_) => return None,
        Command::ZoomIn => (Key::Char('='), accel(false)),
        Command::ZoomOut => (Key::Char('-'), accel(false)),
        Command::ActualSize => (Key::Char('0'), accel(false)),
        Command::Settings => (Key::Char(','), accel(false)),
        Command::ToggleFavorite => (Key::Char('d'), accel(false)),
        Command::ShowHistory if mac => (Key::Char('y'), accel(false)),
        Command::ShowHistory => (Key::Char('h'), accel(false)),
        Command::ShowFavorites if mac => (Key::Char('b'), mods(false, false, true, true)),
        Command::ShowFavorites => (Key::Char('b'), accel(false)),
        Command::ToggleLaneFavorite => (Key::Char('d'), accel(true)),
        Command::TogglePreview => (Key::Char('p'), accel(true)),
        Command::SaveAs => (Key::Char('s'), accel(false)),
        Command::Quit => (Key::Char('q'), accel(false)),
        Command::OpenFile => (Key::Char('o'), accel(false)),
        Command::ShowWebInspector if mac => (Key::Char('i'), mods(false, false, true, true)),
        Command::ShowWebInspector => (Key::Char('i'), accel(true)),
        Command::ShowJavaScriptConsole if mac => (Key::Char('c'), mods(false, false, true, true)),
        Command::ShowJavaScriptConsole => (Key::Char('j'), accel(true)),
        Command::ShowPageSource if mac => (Key::Char('u'), mods(false, false, true, true)),
        Command::ShowPageSource => (Key::Char('u'), accel(false)),
        Command::EmptyCaches if mac => (Key::Char('e'), mods(false, false, true, true)),
        Command::EmptyCaches => return None,
        Command::OpenTerminal if mac => (Key::Char('t'), mods(false, false, true, true)),
        Command::OpenTerminal => (Key::Char('`'), accel(true)),
    };
    Some(Chord { key, mods })
}

pub fn command(system: System, key: Chord) -> Option<Command> {
    let plus = Mods { shift: key.mods.shift, ..Mods { ctrl: true, ..Mods::default() } };
    if system == System::Linux && key.key == Key::Char('+') && key.mods == plus {
        return Some(Command::ZoomIn);
    }
    Command::ALL.into_iter().find(|&c| chord(system, c) == Some(key) || second_key(system, c) == Some(key))
}
```

### The second keys

Next and Previous row have a second key each, and no other command has
one. The menus show each command's first key (`chord`); the Keyboard
Shortcuts window lists both, where both reach the browser.

On Linux they are Ctrl+Page Down and Ctrl+Page Up (G33, the Human's
ruling of 2026-11-24): GNOME Terminal's keys for its next and previous
tab, and Chrome's beside Ctrl+Tab (its keyboard shortcuts page for
Windows and Linux, checked 2026-11-24). They are the way out of a
terminal: the browser's from anywhere, a terminal included (`routed`,
below), so the keyboard can leave a terminal, which takes every other
key (Ctrl+Tab too). Shells and terminal programs rarely use Ctrl with
Page Up or Page Down; a program that does no longer hears them in Mako.

On the Mac the first keys, ⇧⌘] and ⇧⌘[, are already the way out: ⌘
keys are the menu's before a terminal sees them ("Where a key goes",
below), so they change rows from a terminal too. Their second keys are
⌃Tab and ⌃⇧Tab, Safari's other keys for its tabs (Apple's Safari
keyboard shortcuts page: "Control-Tab or Shift-Command-]", checked
2026-11-25), which stay the terminal's while one is active. The Mac's
keyboards mostly have no Page Up or Page Down (Fn with an arrow types
them), and its browsers' tab keys are others, so Linux's way out isn't
the Mac's (G33 is Linux's).

```rust
pub fn second_key(system: System, command: Command) -> Option<Chord> {
    let ctrl = Mods { ctrl: true, ..Mods::default() };
    let ctrl_shift = Mods { shift: true, ..ctrl };
    match (system, command) {
        (System::Linux, Command::NextRow) => Some(Chord { key: Key::PageDown, mods: ctrl }),
        (System::Linux, Command::PreviousRow) => Some(Chord { key: Key::PageUp, mods: ctrl }),
        (System::Mac, Command::NextRow) => Some(Chord { key: Key::Tab, mods: ctrl }),
        (System::Mac, Command::PreviousRow) => Some(Chord { key: Key::Tab, mods: ctrl_shift }),
        _ => None,
    }
}
```

### Where a key goes

What holds the keyboard decides where a command's key goes (D166):

- `Holder::Page`, a web page's view (a PDF is one too): a reserved key is
  the browser's at once (`Route::Now`), before the page sees it, so the
  page can't take it; any other goes to the page first, and is the
  browser's only if the page doesn't take it (`Route::AfterPage`), as in
  Chrome. Except Back, Forward and Home on Linux, whose keys are Alt with
  an arrow or Home: WebKitGTK's own handling of those keys (scrolling)
  takes every one the page leaves, so none would ever come back to the
  browser (seen in the `keys` scenario: a page that took no key saw
  Alt+Left, and the browser never heard it). So they are the browser's at
  once, as Epiphany, WebKitGTK's own browser, makes them accelerators of
  its window, before the page; a page can't take them, as it can in
  Chrome.
- `Holder::Terminal`: every key is the terminal's (`Route::Pass`), the
  reserved ones included (Ctrl+W deletes a word), but the way out
  (Ctrl+Page Down and Ctrl+Page Up, above).
- `Holder::Ours`, one of the browser's own views (the bar, which holds the
  keyboard for the launcher, D118; the pane; an error page; a page's
  dialog; the popup, D180): every key is the browser's at once, but
  Escape, which is the view's own (it ends the field's edit, answers a
  dialog, or closes the ☰ menu or its panel).

On Linux a second key, the way out, is the browser's at once wherever
the keyboard is, before the terminal or the page sees it (`routed`):
`route` says where a command's first key goes, and `routed` where a key
goes, which the platform asks of each key it reads.

That is Linux. On the Mac every command is a menu item, and the menu
takes its key before any view does (wry's web view hands every ⌘ key to
the menu, `macos.md`, "The menu bar"), so a page can take none of them
there, reserved or not: a known difference, until the menus give the page
the first look. In a terminal ⌘ keys are the app's and Ctrl keys the
terminal's, as in every Mac terminal, so ⇧⌘] and ⇧⌘[ change rows from
it, and the only clash is Next and Previous row's second keys, ⌃Tab and
⌃⇧Tab: they are the terminal's (`routed`), their hidden items greyed
while it is active (`MenuItemState::second_key`), so the key falls
through to it.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Holder {
    Page,
    Terminal,
    Ours,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Route {
    Now,
    AfterPage,
    Pass,
}

pub fn route(system: System, holder: Holder, command: Command) -> Route {
    match (system, holder) {
        (System::Linux, Holder::Terminal) => Route::Pass,
        (System::Linux, Holder::Page) if command.reserved() || matches!(command, Command::Back | Command::Forward | Command::Home) => {
            Route::Now
        }
        (System::Linux, Holder::Page) => Route::AfterPage,
        (System::Linux, Holder::Ours) if command == Command::Stop => Route::Pass,
        _ => Route::Now,
    }
}

pub fn routed(system: System, holder: Holder, key: Chord) -> Option<(Command, Route)> {
    let command = command(system, key)?;
    let second = second_key(system, command) == Some(key);
    let route = match (system, holder) {
        (System::Linux, _) if second => Route::Now,
        (System::Mac, Holder::Terminal) if second => Route::Pass,
        _ => route(system, holder, command),
    };
    Some((command, route))
}
```

### Keys in flight

A web view's key the page didn't take comes round a second time: on
Linux, WebKitGTK gives it to GTK again, to whatever has the focus then,
and the view it came from lets its own next key go by. If the keyboard
has moved in between, that key must go back to the view it was first
given to (`wrapper/linux.md`, "The keys", which says why). So the
platform remembers each key it passes on to a view (`sent`) and asks, of
each key, whether it is one coming round, and whose (`came_round`).

A key is known by what WebKit's copy keeps of it (`KeySeen`): press or
release, its time, its key and its modifiers. A key with no time (0, as
a synthetic event may have) can't be told from another, so it is never
remembered and never matched: it goes on as any key did before.

The keys are kept per view, in the order the view was given them. WebKit
answers a view's keys in that order, so when one comes round, every
key that view was given before it has been answered, taken by the page
(a taken key never comes round): they are dropped with it. That is the
only bound that matters, but a page that takes every press and every
release never has a key come round, so a view keeps at most
`KEYS_PER_VIEW`, far more than could be waiting on any page (a page
that slow would be thousands of keys behind), and the oldest goes
first. A view gone (`ended`) takes its keys with it.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct KeySeen {
    pub release: bool,
    pub time: u32,
    pub keycode: u16,
    pub keyval: u32,
    pub state: u32,
}

pub const KEYS_PER_VIEW: usize = 4096;

#[derive(Debug)]
pub struct KeysInFlight<V> {
    views: Vec<(V, std::collections::VecDeque<KeySeen>)>,
}

impl<V> Default for KeysInFlight<V> {
    fn default() -> Self {
        KeysInFlight { views: Vec::new() }
    }
}

impl<V: PartialEq + Clone> KeysInFlight<V> {
    pub fn sent(&mut self, view: V, key: KeySeen) {
        if key.time == 0 {
            return;
        }
        let i = match self.views.iter().position(|(v, _)| *v == view) {
            Some(i) => i,
            None => {
                self.views.push((view, std::collections::VecDeque::new()));
                self.views.len() - 1
            }
        };
        let keys = &mut self.views[i].1;
        if keys.len() == KEYS_PER_VIEW {
            keys.pop_front();
        }
        keys.push_back(key);
    }

    pub fn came_round(&mut self, key: KeySeen) -> Option<V> {
        if key.time == 0 {
            return None;
        }
        let (i, at) = self.views.iter().enumerate().find_map(|(i, (_, keys))| keys.iter().position(|k| *k == key).map(|at| (i, at)))?;
        self.views[i].1.drain(..=at);
        if self.views[i].1.is_empty() {
            return Some(self.views.remove(i).0);
        }
        Some(self.views[i].0.clone())
    }

    pub fn ended(&mut self, view: &V) {
        self.views.retain(|(v, _)| v != view);
    }

    pub fn waiting(&self, view: &V) -> usize {
        self.views.iter().find(|(v, _)| v == view).map_or(0, |(_, keys)| keys.len())
    }
}
```

### Opening a link behind

A middle click on a link, or a click with Ctrl (Linux) or ⌘ (the Mac),
opens it in a new row in the background (D166, D126), as browsers open a
background tab; and so does Return with Ctrl or ⌘ on a link that has the
keyboard, as in Chrome, which the engine reports with no button
(`Button::Keyboard`; WebKitGTK may report the left, as for a click). With Shift too, browsers open it in front instead; Mako
leaves that click to the engine for now, as a plain click (unchanged
from before). A Ctrl-click on the Mac is a right click, and gets the
link menu. The platform says which button it was (`Button`).

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Button {
    Left,
    Middle,
    Keyboard,
    Other,
}

pub fn opens_behind(system: System, button: Button, mods: Mods) -> bool {
    let modifier = match system {
        System::Linux => mods.ctrl && !mods.command,
        System::Mac => mods.command && !mods.ctrl,
    };
    let pressed = button == Button::Middle || (matches!(button, Button::Left | Button::Keyboard) && modifier);
    !mods.shift && !mods.alt && pressed
}
```

Only the user opens a link behind (D96). Where the engine says whether
the user made a link's action (WebKitGTK's `is_user_gesture`), that
decides it; where it doesn't (WebKit on macOS publishes no such word),
the platform counts the presses and keys it sees itself, in the view,
before the engine does (M5's review, R2: the Human's ruling, option b;
`macos.md`, "Opened behind only after a press"). `PressSeen` is that
count, held by one view. Each press or key in the view is told to it
(`saw`), with its button and modifiers: one that opens a link behind
(`opens_behind`) adds one; any other (a plain click, a right click, a
key that isn't the one that opens a link) sets it back to none. A link
the engine then reports as opened behind is opened only if the count
isn't none, and spends one (`take`), so each press opens at most one
link, and two quick ⌘-clicks open both even if the engine reports the
first after the second press. The view's page being replaced (its main
frame's commit) sets it back to none too (`clear`), so a press left
unspent on one page can't be spent by a page that replaces it. The count
is held to `MAX_PRESSES_IN_HAND` (two): enough for two quick ⌘-clicks
reported late, while a run of ⌘-clicks that open nothing (a web app's
⌘-click to select, say) leaves the page at most two opens to spend.
Limits, stated: a page that isn't replaced (a single-page app changing
its address in place, or a page the user simply left for the bar) keeps
its unspent presses until the next ordinary press or key in it; within
that, a page can open at most two rows of its own. No time is kept
(D57).

```rust
#[derive(Debug, Default)]
pub struct PressSeen {
    count: std::cell::Cell<u32>,
}

pub const MAX_PRESSES_IN_HAND: u32 = 2;

impl PressSeen {
    pub fn saw(&self, system: System, button: Button, mods: Mods) {
        let count = if opens_behind(system, button, mods) { (self.count.get() + 1).min(MAX_PRESSES_IN_HAND) } else { 0 };
        self.count.set(count);
    }

    pub fn take(&self) -> bool {
        let count = self.count.get();
        self.count.set(count.saturating_sub(1));
        count > 0
    }

    pub fn clear(&self) {
        self.count.set(0);
    }
}
```

### The menus

The menus holding the commands, D180's on each system (`menus`), each
with its items in order (`None` a separator). On the Mac, the menu bar's
menus after the app menu: File, Edit, View, History, Develop, Window and
Help, Develop there only while Show Develop menu is on (D289; Safari's
place for it, between its Bookmarks and Window menus);
the Mac's wrapper builds each, the Edit menu's items after the Mac's own
editing items, and adds the Mac's own items to the others (`macos.md`,
"The menu bar"). The app menu's own commands, Settings… and Quit (D180:
About, Settings…, then the Mac's own, then Quit), are `APP_MENU`, which
the wrapper puts after About and last: Quit is Mako's own item, in the
place of AppKit's, so that ⌘Q asks about unsaved edits as closing the
window does (W5 task 10). On
Linux, the ☰ menu (`BUTTON_MENU`, the ☰ button's): its top level is a
short list of submenus mirroring the Mac's menu bar, in its order, File,
Edit, View, History, Develop, Window and Help, then a line and Settings…, then a
line and Quit (`BUTTON_MENU_ITEMS`, `None` a line), as GNOME's apps put
Preferences in their main menu and Quit at its foot (W5 task 11); each
submenu holds that Mac menu's items, with lines between the
same groups. Linux differs from the Mac's menus twice: Settings… and
Quit are on the ☰ menu's top level (the Mac's are in its app menu), and there is no
Use Selection for Find, which has no key there (no Linux browser has
the command). The Human ruled so on 2026-12-05,
reversing one menu of sections with every item one press away (Firefox's
and Chrome's ☰ menus there): with every command in it, that menu was
taller than a window of the first size, 800 px, so it scrolled under
the bar there, and it grew with every command added. The Mac's bar has the ☰ button
too, but there it opens the Settings window, not a menu (`MenuButton`;
the Human, 2026-11-24), since the menu bar holds the menus. Every command
with a key has one item (D180), on each system, in a menu or among
`top_items` (the Mac's app menu's, Linux's ☰ menu's own); of those
without one, two open their panels, and the rest (Open as Table, New
Document, Disable Caches, the User Agent's, and on Linux Empty Caches)
are items browsers give no key. Add to / Remove from Favorites (M6 T16)
is in History, after Home, on both: the menus have no Bookmarks menu
(Safari's) while the favorites are one list. M6 T36's Show History and
Show Favorites, and Add Lane to Favorites beside Add to Favorites, are
there too, on both, in History after Home with a line between each
group, as Safari's History puts Show All History in its own group. Add Lane to
Favorites is a menu item, not a new control in the pane: the pane has
no menu of its own (the least new interface, the Agent's choice,
flagged). File holds New Document after New Lane and Open File… before
Open Address (D290), as Safari's File holds New Tab and Open File…
before Open Location. Develop holds D289's items in D289's order: the
three inspector items, a line, Empty Caches and Disable Caches, a line,
User Agent's submenu, a line, Open Terminal.

```rust
pub const APP_MENU: &[Command] = &[Command::Settings, Command::Quit];

pub type Menus = &'static [(&'static str, &'static [Option<Command>])];

const FILE_MENU: &[Option<Command>] = &[
    Some(Command::NewRow),
    Some(Command::NewDocument),
    Some(Command::ReopenClosedRow),
    None,
    Some(Command::OpenFile),
    Some(Command::OpenAddress),
    None,
    Some(Command::CloseRow),
    None,
    Some(Command::SaveAs),
    Some(Command::Print),
];

const DEVELOP_MENU: &[Option<Command>] = &[
    Some(Command::ShowWebInspector),
    Some(Command::ShowJavaScriptConsole),
    Some(Command::ShowPageSource),
    None,
    Some(Command::EmptyCaches),
    Some(Command::DisableCaches),
    None,
    Some(Command::UserAgent(UserAgent::Default)),
    Some(Command::UserAgent(UserAgent::SafariMac)),
    Some(Command::UserAgent(UserAgent::SafariIphone)),
    Some(Command::UserAgent(UserAgent::SafariIpad)),
    Some(Command::UserAgent(UserAgent::Chrome)),
    Some(Command::UserAgent(UserAgent::Edge)),
    Some(Command::UserAgent(UserAgent::Firefox)),
    None,
    Some(Command::OpenTerminal),
];

const MAC_MENUS: Menus = &[
    ("File", FILE_MENU),
    ("Edit", &[Some(Command::Find), Some(Command::FindNext), Some(Command::FindPrevious), Some(Command::UseSelectionForFind)]),
    (
        "View",
        &[
            Some(Command::ToggleRows),
            Some(Command::ShowDownloads),
            None,
            Some(Command::Reload),
            Some(Command::Stop),
            None,
            Some(Command::ZoomIn),
            Some(Command::ZoomOut),
            Some(Command::ActualSize),
            None,
            Some(Command::TogglePreview),
            Some(Command::OpenAsTable),
        ],
    ),
    (
        "History",
        &[
            Some(Command::Back),
            Some(Command::Forward),
            Some(Command::Home),
            None,
            Some(Command::ShowHistory),
            Some(Command::ShowFavorites),
            None,
            Some(Command::ToggleFavorite),
            Some(Command::ToggleLaneFavorite),
            None,
            Some(Command::ClearBrowsingData),
        ],
    ),
    ("Develop", DEVELOP_MENU),
    ("Window", &[Some(Command::NextRow), Some(Command::PreviousRow)]),
    ("Help", &[Some(Command::KeyboardShortcuts)]),
];

pub const BUTTON_MENU: Menus = &[
    ("File", FILE_MENU),
    ("Edit", &[Some(Command::Find), Some(Command::FindNext), Some(Command::FindPrevious)]),
    (
        "View",
        &[
            Some(Command::ToggleRows),
            Some(Command::ShowDownloads),
            None,
            Some(Command::Reload),
            Some(Command::Stop),
            None,
            Some(Command::ZoomIn),
            Some(Command::ZoomOut),
            Some(Command::ActualSize),
            None,
            Some(Command::TogglePreview),
            Some(Command::OpenAsTable),
        ],
    ),
    (
        "History",
        &[
            Some(Command::Back),
            Some(Command::Forward),
            Some(Command::Home),
            None,
            Some(Command::ShowHistory),
            Some(Command::ShowFavorites),
            None,
            Some(Command::ToggleFavorite),
            Some(Command::ToggleLaneFavorite),
            None,
            Some(Command::ClearBrowsingData),
        ],
    ),
    ("Develop", DEVELOP_MENU),
    ("Window", &[Some(Command::NextRow), Some(Command::PreviousRow)]),
    ("Help", &[Some(Command::KeyboardShortcuts)]),
];

pub const BUTTON_MENU_ITEMS: &[Option<Command>] = &[Some(Command::Settings), None, Some(Command::Quit)];

pub fn menus(system: System) -> Menus {
    match system {
        System::Mac => MAC_MENUS,
        System::Linux => BUTTON_MENU,
    }
}

pub fn top_items(system: System) -> Vec<Command> {
    match system {
        System::Mac => APP_MENU.to_vec(),
        System::Linux => BUTTON_MENU_ITEMS.iter().flatten().copied().collect(),
    }
}
```

One menu holds a submenu of its own: Develop's User Agent, its seven
items, which `Command::submenu` names. A menu's entries list them in
place, and `level_rows` is the menu as it shows (`MenuRow`): each item a row, but
a submenu's items, which are one row opening that submenu, at its first
item's place; `nested_menus` is each such submenu with its items, in
order. Both systems' menus are drawn from these (the Mac's menu bar,
`macos.md`; the ☰ menu, `button_menu` below), so the two can't nest
differently. A submenu's title is none of the menus' own.

```rust
pub const USER_AGENT_MENU: &str = "User Agent";

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MenuRow {
    Item(Command),
    Opens(&'static str),
}

impl Command {
    pub fn submenu(self) -> Option<&'static str> {
        matches!(self, Command::UserAgent(_)).then_some(USER_AGENT_MENU)
    }
}

pub fn level_rows(entries: &[Option<Command>]) -> Vec<Option<MenuRow>> {
    let mut rows = Vec::new();
    for entry in entries {
        match entry.and_then(Command::submenu) {
            Some(title) if rows.contains(&Some(MenuRow::Opens(title))) => {}
            Some(title) => rows.push(Some(MenuRow::Opens(title))),
            None => rows.push(entry.map(MenuRow::Item)),
        }
    }
    rows
}

pub fn nested_menus(entries: &[Option<Command>]) -> Vec<(&'static str, Vec<Command>)> {
    let mut nested: Vec<(&'static str, Vec<Command>)> = Vec::new();
    for &command in entries.iter().flatten() {
        if let Some(title) = command.submenu() {
            match nested.iter_mut().find(|(t, _)| *t == title) {
                Some((_, items)) => items.push(command),
                None => nested.push((title, vec![command])),
            }
        }
    }
    nested
}
```

Which commands can act on a kind of viewer at all, whatever its state
(`Command::acts_on`), is one rule, which both the menus' greying
(`menu_items`, below) and the Keyboard Shortcuts window's lists
(`shortcuts`) follow, so the two can't drift apart (T9a's review, round
1): every command on a web page (its state then decides, below); on the
launcher, not those acting on a web page only (Reload, Stop, Back,
Forward, Print, find and zoom, and the Develop menu's inspector items,
`inspects`), but Home, which opens home there while
home is an address (whether it does now is `can_go_home`'s, the bar's
rule, so the two can't disagree either); on a
terminal, not those acting on a web page only. The rule is the same on
both systems (on the Mac Next and Previous row act on a terminal by
⇧⌘] and ⇧⌘[; their ⌃Tab is the terminal's, `routed`). An error page
over a viewer (D141) is judged as a page's place, by its own state.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Viewer {
    Page,
    Launcher,
    Terminal,
}

impl Command {
    pub fn acts_on(self, viewer: Viewer) -> bool {
        use Command as C;
        let web_only = matches!(
            self,
            C::Reload
                | C::Stop
                | C::Back
                | C::Forward
                | C::Print
                | C::Find
                | C::FindNext
                | C::FindPrevious
                | C::UseSelectionForFind
                | C::ZoomIn
                | C::ZoomOut
                | C::ActualSize
                | C::ToggleFavorite
                | C::ToggleLaneFavorite
                | C::TogglePreview
                | C::SaveAs
                | C::OpenAsTable
        ) || self.inspects();
        match viewer {
            Viewer::Page => true,
            Viewer::Launcher => !web_only,
            Viewer::Terminal => !web_only,
        }
    }

    pub fn on_markdown(self) -> Option<bool> {
        match self {
            Command::TogglePreview | Command::SaveAs => Some(true),
            Command::OpenAsTable => Some(false),
            _ => None,
        }
    }
}
```

`menu_items` is each command's item as it is now: its title, whether it
is for the active viewer's kind at all (`kind`), and whether it applies
now (`enabled`, never without `kind`). The two are one rule: `kind`
is what the command is for (`on_markdown`, `acts_on`), and `enabled`
its arm's state within that, so they can't drift apart. The Mac's menu bar
greys an item that doesn't apply now, whatever the reason (D180); Linux's
☰ menu leaves out an item not for this kind of viewer, and greys one that
is but doesn't apply now (the Human, 2026-12-05: hidden by the page's
kind, as the Edit/Preview toggle and Save As… only on Markdown
pages; greyed by the moment, as menus keep Back, Zoom Out, Actual Size
and Stop and grey them; `popup_state`, under "The ☰ menu and the
panels"). An item is hidden only where its feature can never apply: on
a terminal and the launcher, what `acts_on` rules out (with nothing
selected the empty view shows a launcher, D54, so it is judged as one);
and on a web page or an error page, the Edit/Preview toggle and Save
As…, which are a Markdown page's; and on a Markdown page, Open as
Table (W6), which is a JSON page's (`on_markdown`: which of the two kinds
of page an item is only for, if either). Everything else is for every
kind, and its state decides: find, zoom and printing are greyed on a
Markdown page, as they aren't built for its view yet (D139), not hidden. What the
active viewer is and can do is read from the bar's state last sent
(`last_bar`), which says it: a web page (with an address shown, not a
terminal, the launcher, the empty view or an error page) can reload, and
a failed load's error page too (`can_reload`); Back and Forward as the bar
shows them; Stop while a page loads. A Markdown page (`markdown`) has an
address shown, so it can reload, as its own Reload reads the file again.
Before the bar's first state, none of those four applies. Close row needs something shown; Home is enabled where the bar's Home
button is (`can_go_home`, below). Reopen needs a page kept
(`can_reopen`). Next and Previous need a row to go to, among the rows
they walk (`walkable`: the rows the pane draws, a collapsed section's
not counted but for the selected row). Find, zoom and print apply to a web page
only (D139: with an address shown, not its error page, nor yet a
Markdown page, whose view they don't act on);
Zoom In not at the last zoom level, Zoom Out not at the first, and Actual
Size not at the default, as Safari greys them; and none applies where it
can't act on the active viewer's kind (`acts_on`, above). The others always apply,
Clear Browsing Data…, Keyboard Shortcuts, Settings… and Quit among them;
Quit is titled "Quit Mako" on the Mac, as every Mac app's names it, and
"Quit" in Linux's ☰ menu, as GNOME's apps title it. The rows pane's
and the downloads' items say what they will do, Show while closed and
Hide while open, as the Mac's own Show and Hide items do. Add to Favorites applies where the bar's star does (`starrable`),
and is Remove from Favorites while the shown page is starred
(`starred`), as the star's own label says. Add Lane to Favorites applies
where the selected lane can be one (`lane_target`), and is Remove Lane
from Favorites while it is. Show History and Show Favorites always
apply. Open as Table, last in View on both, applies where the page shown
is a web page whose address is a local JSON file's, and is Open as Text
while that page is in the grid (`shows_as_table`, above); a CSV's, TSV's,
Parquet's or Arrow's grid has no use for it.

The Develop menu's items (`Command::develop`) are for no kind while Show
Develop menu is off (D289): the ☰ menu leaves them out, so its Develop
submenu is hidden, and the Mac's menu bar has no Develop menu then
(`macos.md`, "The menu bar", told by `show`), so their keys do nothing,
and nor do they from Linux's keys (`main.md`, "The browser's commands",
asks `menu_applies` of a Develop command). While it is on, the three
inspector items (`inspects`) are for a web page only (D220): not for the
launcher, a terminal, a Markdown page, a table grid (a table file's
page, or a JSON page in the grid, `shows_as_table`) or an error page,
where the Mac greys them and the ☰ menu leaves them out, and so are the
User Agent's seven (`for_web_pages`: a page's agent is a web page's);
the others are for every kind, and always apply. New Document and Open File… always
apply, but for one exception: on the Mac, where a page in full screen
has a window of its own, Open File… does nothing over that page
(`main.md`, "The browser's commands"). Two kinds of item carry a mark (`checked`): Disable Caches, a
check mark while caches are off, and the User Agent's seven, the one
in use checked, as Safari marks them. Disable Caches is greyed where the
platform can't do it (`caches_available`, which main sets from
`wrapper::can_disable_caches`: a macOS without the private call the Mac
uses for it, `macos.md`, "Caches"). Disable Caches is checked while
`caches_off` says caches are off, which main keeps (D295: for the whole
browser, until quit or Develop turns off, never saved; `main.md`, "The Develop menu"). The
User Agent checked is the active page's (`agent`, from `agents`, which
main keeps by page id: per page, until quit or Develop turns off, never saved, D295); a page
none was chosen for, and every page that isn't a web page, is at
Default.

```rust
impl Ui {
    pub fn agent(&self, page: &str) -> UserAgent {
        self.agents.get(page).copied().unwrap_or(UserAgent::Default)
    }
}
```

`menu_applies` says whether a command's item is in this system's menus
(`top_items` included) and applies now: what main asks before
it runs an item the ☰ menu's page names (`main.md`, "The popup"), so a
message can't run what the menus grey, hide or don't hold (Use Selection
for Find isn't in Linux's). The Mac has no ☰ menu (`MenuButton`), so its
answer is its menu bar's.

`second_key` says whether the item's second key (`second_key`, above)
is the browser's now: the item is enabled and the key reaches the
browser from what holds the keyboard (`routed`). The Mac's menu bar
gives each second key a hidden item of its own, greyed by this, so
⌃Tab goes on to a terminal (`macos.md`, "The menu bar"); Linux reads
its keys itself (`routed`), and its ☰ menu shows first keys only.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct MenuItemState {
    pub command: Command,
    pub title: &'static str,
    pub kind: bool,
    pub enabled: bool,
    pub second_key: bool,
    pub checked: Option<bool>,
}

impl Ui {
    pub fn menu_items(&self, system: System) -> Vec<MenuItemState> {
        let bar = self.last_bar.as_ref();
        let web = bar.is_some_and(|b| !b.refused && !b.terminal && !b.empty_page && !b.nothing_shown && !b.url.is_empty());
        let markdown = bar.is_some_and(|b| b.markdown || b.markdown_mode.is_some());
        let view = web && !markdown;
        let focused = self.rows.focused_page();
        let viewer = match focused {
            _ if bar.is_some_and(|b| b.refused) => None,
            Some(p) if p.kind == Kind::Terminal => Some(Viewer::Terminal),
            Some(p) if p.is_launcher() => Some(Viewer::Launcher),
            None => Some(Viewer::Launcher),
            _ => None,
        };
        let grid = focused.is_some_and(|p| p.kind == Kind::Page && (crate::grid::is_table(&p.url) || self.shows_as_table(p)));
        let inspectable = view && !grid;
        let rows = self.rows.walkable(self.rows.selected()).len();
        let can_move = rows > 1 || (rows == 1 && self.rows.selected().is_none());
        Command::ALL
            .into_iter()
            .map(|command| {
                let now = match command {
                    Command::NewRow
                    | Command::OpenAddress
                    | Command::ToggleRows
                    | Command::ShowDownloads
                    | Command::ClearBrowsingData
                    | Command::KeyboardShortcuts
                    | Command::Settings
                    | Command::Quit
                    | Command::ShowHistory
                    | Command::ShowFavorites
                    | Command::NewDocument
                    | Command::OpenFile
                    | Command::ShowWebInspector
                    | Command::ShowJavaScriptConsole
                    | Command::ShowPageSource
                    | Command::EmptyCaches
                    | Command::UserAgent(_)
                    | Command::OpenTerminal => true,
                    Command::DisableCaches => self.caches_available,
                    Command::ReopenClosedRow => self.rows.can_reopen(),
                    Command::CloseRow => focused.is_some(),
                    Command::Home => self.can_go_home(bar.is_some_and(|b| b.refused)),
                    Command::Reload => web || bar.is_some_and(|b| b.refused && b.can_reload),
                    Command::Stop => bar.is_some_and(|b| b.loading && !b.refused),
                    Command::Back => bar.is_some_and(|b| b.can_go_back),
                    Command::Forward => bar.is_some_and(|b| b.can_go_forward),
                    Command::NextRow | Command::PreviousRow => can_move,
                    Command::Print | Command::Find | Command::FindNext | Command::FindPrevious | Command::UseSelectionForFind => view,
                    Command::ToggleFavorite => bar.is_some_and(|b| b.starrable),
                    Command::ToggleLaneFavorite => self.lane_target().is_some(),
                    Command::TogglePreview => bar.is_some_and(|b| matches!(b.markdown_mode, Some(Mode::Edit | Mode::Preview))),
                    Command::SaveAs => bar.is_some_and(|b| b.markdown_mode.is_some()),
                    Command::OpenAsTable => web && focused.is_some_and(|p| p.kind == Kind::Page && crate::grid::is_json(&p.url)),
                    Command::ZoomIn | Command::ZoomOut | Command::ActualSize => {
                        view && focused.is_some_and(|p| next_zoom(self.zoom_of(&p.id), command, self.settings.zoom) != self.zoom_of(&p.id))
                    }
                };
                let develop = !command.develop() || (self.settings.develop && (!command.for_web_pages() || inspectable));
                let kind = develop && command.on_markdown().is_none_or(|m| m == markdown) && viewer.is_none_or(|v| command.acts_on(v));
                let enabled = kind && now;
                let holder = if viewer == Some(Viewer::Terminal) { Holder::Terminal } else { Holder::Ours };
                let second = enabled
                    && second_key(system, command).is_some_and(|k| routed(system, holder, k).is_some_and(|(_, r)| r != Route::Pass));
                let title = if command == Command::Quit && system == System::Mac { "Quit Mako" } else { self.title(command) };
                let checked = match command {
                    Command::DisableCaches => Some(self.caches_off),
                    Command::UserAgent(agent) => {
                        Some(agent == focused.filter(|_| inspectable).map_or(UserAgent::Default, |p| self.agent(&p.id)))
                    }
                    _ => None,
                };
                MenuItemState { command, title, kind, enabled, second_key: second, checked }
            })
            .collect()
    }

    pub fn menu_applies(&self, system: System, command: Command) -> bool {
        let shown = top_items(system).contains(&command) || menus(system).iter().any(|(_, items)| items.contains(&Some(command)));
        shown && self.menu_items(system).iter().any(|i| i.command == command && i.enabled)
    }

    fn title(&self, command: Command) -> &'static str {
        match command {
            Command::ToggleRows if self.pane_open() => "Hide Sidebar",
            Command::ShowDownloads if self.right_open && self.right_tab == RightTab::Downloads => "Hide Downloads",
            Command::ToggleFavorite if self.last_bar.as_ref().is_some_and(|b| b.starred) => "Remove from Favorites",
            Command::ToggleLaneFavorite if self.lane_starred() => "Remove Lane from Favorites",
            Command::TogglePreview if self.last_bar.as_ref().is_some_and(|b| b.markdown_mode != Some(Mode::Edit)) => "Show Editor",
            Command::OpenAsTable if self.rows.focused_page().is_some_and(|p| self.shows_as_table(p)) => "Open as Text",
            _ => title(command),
        }
    }
}
```

`title` is a command's title where it has one alone: the rows pane's
and the downloads' Show, and every other's own, which the Keyboard
Shortcuts window lists them by, the toggles as "Show or Hide".

```rust
fn title(command: Command) -> &'static str {
    match command {
        Command::NewRow => "New Lane",
        Command::ReopenClosedRow => "Reopen Closed Lane",
        Command::OpenAddress => "Open Address",
        Command::CloseRow => "Close Lane",
        Command::ToggleRows => "Show Sidebar",
        Command::ShowDownloads => "Show Downloads",
        Command::Reload => "Reload Page",
        Command::Stop => "Stop",
        Command::Back => "Back",
        Command::Forward => "Forward",
        Command::Home => "Home",
        Command::NextRow => "Next Lane",
        Command::PreviousRow => "Previous Lane",
        Command::Print => "Print…",
        Command::Find => "Find…",
        Command::FindNext => "Find Next",
        Command::FindPrevious => "Find Previous",
        Command::UseSelectionForFind => "Use Selection for Find",
        Command::ZoomIn => "Zoom In",
        Command::ZoomOut => "Zoom Out",
        Command::ActualSize => "Actual Size",
        Command::ClearBrowsingData => "Clear Browsing Data…",
        Command::KeyboardShortcuts => "Keyboard Shortcuts",
        Command::Settings => "Settings…",
        Command::ToggleFavorite => "Add to Favorites",
        Command::ShowHistory => "Show History",
        Command::ShowFavorites => "Show Favorites",
        Command::ToggleLaneFavorite => "Add Lane to Favorites",
        Command::TogglePreview => "Show Preview",
        Command::SaveAs => "Save As…",
        Command::OpenAsTable => "Open as Table",
        Command::Quit => "Quit",
        Command::NewDocument => "New Document",
        Command::OpenFile => "Open File…",
        Command::ShowWebInspector => "Show Web Inspector",
        Command::ShowJavaScriptConsole => "Show JavaScript Console",
        Command::ShowPageSource => "Show Page Source",
        Command::EmptyCaches => "Empty Caches",
        Command::DisableCaches => "Disable Caches",
        Command::UserAgent(agent) => agent.title(),
        Command::OpenTerminal => "Open Terminal",
    }
}
```

### How a key is written

`key_label` writes a key as the system writes it in its menus, for the
☰ menu and the Keyboard Shortcuts window. On Linux, as GTK's, Firefox's
and Chrome's menus there: the modifiers by name, Ctrl, Alt, Shift and
Super in that order, then the key, joined with `+`; a letter in upper
case, Escape as `Esc`, the arrows, Home, Page Up and Page Down by name (GTK
writes the last two so); and Zoom In's `=`
as `+`, since Ctrl++ is Zoom In there too (`command`) and Firefox writes
it so (`=` is no other command's key). On the Mac, as AppKit draws a key
equivalent in a menu: ⌃⌥⇧⌘ in that order, then the key, with Tab as ⇥,
Escape as ⎋, the arrows as ← and →, Home as ↖, and Page Up and Page
Down as ⇞ and ⇟ (no Mac key uses them, `second_key`).

```rust
pub fn key_label(system: System, chord: Chord) -> String {
    let m = chord.mods;
    let mac = system == System::Mac;
    let key = match chord.key {
        Key::Tab if mac => "⇥".to_string(),
        Key::Escape if mac => "⎋".to_string(),
        Key::Left if mac => "←".to_string(),
        Key::Right if mac => "→".to_string(),
        Key::Home if mac => "↖".to_string(),
        Key::PageUp if mac => "⇞".to_string(),
        Key::PageDown if mac => "⇟".to_string(),
        Key::Tab => "Tab".to_string(),
        Key::Escape => "Esc".to_string(),
        Key::Left => "Left".to_string(),
        Key::Right => "Right".to_string(),
        Key::Home => "Home".to_string(),
        Key::PageUp => "Page Up".to_string(),
        Key::PageDown => "Page Down".to_string(),
        Key::Char('=') if !mac => "+".to_string(),
        Key::Char(c) => c.to_uppercase().collect(),
    };
    if mac {
        let mods = [(m.ctrl, "⌃"), (m.alt, "⌥"), (m.shift, "⇧"), (m.command, "⌘")];
        let mut label: String = mods.iter().filter(|(on, _)| *on).map(|(_, s)| *s).collect();
        label.push_str(&key);
        label
    } else {
        let mods = [(m.ctrl, "Ctrl"), (m.alt, "Alt"), (m.shift, "Shift"), (m.command, "Super")];
        let mut parts: Vec<&str> = mods.iter().filter(|(on, _)| *on).map(|(_, s)| *s).collect();
        parts.push(&key);
        parts.join("+")
    }
}
```

### The keyboard shortcuts

The Keyboard Shortcuts window (D180) lists Mako's keys per viewer, made
here from the bindings themselves (`chord`, `second_key` and `routed`),
each command with the keys of it that reach the browser there, joined
by "or" (Next row is Ctrl+Tab or Ctrl+Page Down in a page), so there is no
second list to drift from them, and the shell's common keys, marked as
the shell's: they are the shell's own, not Mako's, and have no menu
items (D180).

- **Web pages and PDFs**: every command with a key, in `Command::ALL`'s
  order, each marked where a page may use the key first (`page_first`:
  `Route::AfterPage`, as in Chrome).
- **The launcher**: the keys that reach the browser there
  (`Holder::Ours`) and can act on it (`Command::acts_on`, the rule the
  menus grey by, under "The menus"): not those that act on a web page
  only (Reload, Stop, Back, Forward, Print, find and zoom). Home is
  listed: while home is an address it opens it there.
- **A terminal**: the keys that reach the browser while it is active
  (`Holder::Terminal`) and can act on it (`acts_on`). On Linux
  that is the way out alone, Ctrl+Page Down and Ctrl+Page Up (every
  other key is the terminal's, D166), and the group says so in words; on
  the Mac every ⌘ key is Mako's there (⇧⌘] and ⇧⌘[ for the next and
  previous lane), and ⌃Tab the terminal's.

Each command is named by its title (`title`), the toggles by what they
do either way. The Develop menu's keys are listed only while Show
Develop menu is on (`develop`), since they do nothing while it is off
(D289). `Shortcuts` is what the window is sent.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Shortcut {
    #[serde(serialize_with = "command_name")]
    pub command: Command,
    pub title: &'static str,
    pub key: String,
    pub page_first: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct ShortcutGroup {
    pub viewer: &'static str,
    pub title: &'static str,
    pub note: &'static str,
    pub keys: Vec<Shortcut>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct ShellKey {
    pub key: String,
    pub what: &'static str,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Shortcuts {
    pub viewers: Vec<ShortcutGroup>,
    pub shell: Vec<ShellKey>,
}

fn command_name<S: serde::Serializer>(command: &Command, s: S) -> Result<S::Ok, S::Error> {
    s.serialize_str(command.name())
}
```

The shell's keys are the common ones of the shells and terminals of
both systems (bash's and zsh's line editing, the terminal's signals),
written as the system writes keys: each a Ctrl key, but Tab.

```rust
const SHELL_KEYS: [(Key, &str); 10] = [
    (Key::Char('c'), "Interrupt the running program"),
    (Key::Char('d'), "End the input (at an empty prompt, leave the shell)"),
    (Key::Char('z'), "Suspend the running program"),
    (Key::Char('l'), "Clear the screen"),
    (Key::Char('r'), "Search the commands typed before"),
    (Key::Tab, "Complete a command or a file's name"),
    (Key::Char('a'), "Go to the start of the line"),
    (Key::Char('e'), "Go to the end of the line"),
    (Key::Char('w'), "Delete the word before the cursor"),
    (Key::Char('u'), "Delete to the start of the line"),
];

pub fn shortcuts(system: System, develop: bool) -> Shortcuts {
    let keys = |holder: Holder, viewer: Viewer| -> Vec<Shortcut> {
        Command::ALL
            .into_iter()
            .filter(|&c| c.acts_on(viewer) && (develop || !c.develop()))
            .filter_map(|c| {
                let reach: Vec<String> = [chord(system, c), second_key(system, c)]
                    .into_iter()
                    .flatten()
                    .filter(|&k| routed(system, holder, k).is_some_and(|(_, r)| r != Route::Pass))
                    .map(|k| key_label(system, k))
                    .collect();
                (!reach.is_empty()).then(|| Shortcut {
                    command: c,
                    title: match c {
                        Command::ToggleRows => "Show or Hide Sidebar",
                        Command::ShowDownloads => "Show or Hide Downloads",
                        Command::ToggleFavorite => "Add to or Remove from Favorites",
                        Command::ToggleLaneFavorite => "Add Lane to or Remove Lane from Favorites",
                        Command::TogglePreview => "Show Markdown's Editor or Preview",
                        _ => title(c),
                    },
                    key: reach.join(" or "),
                    page_first: route(system, Holder::Page, c) == Route::AfterPage,
                })
            })
            .collect()
    };
    let terminal_note = match system {
        System::Linux => "While a terminal is active every other key is the terminal's, Mako's included (Ctrl+W deletes a word): Ctrl+Page Down and Ctrl+Page Up leave it for the next or previous lane, or click the bar or the sidebar.",
        System::Mac => "While a terminal is active its Control keys are the terminal's, ⌃Tab included; ⌘ keys are Mako's: ⇧⌘] and ⇧⌘[ leave it for the next or previous lane.",
    };
    let viewers = vec![
        ShortcutGroup {
            viewer: "page",
            title: "Web pages and PDFs",
            note: "",
            keys: keys(Holder::Page, Viewer::Page),
        },
        ShortcutGroup {
            viewer: "launcher",
            title: "The launcher",
            note: "",
            keys: keys(Holder::Ours, Viewer::Launcher).into_iter().map(|k| Shortcut { page_first: false, ..k }).collect(),
        },
        ShortcutGroup {
            viewer: "terminal",
            title: "A terminal",
            note: terminal_note,
            keys: keys(Holder::Terminal, Viewer::Terminal).into_iter().map(|k| Shortcut { page_first: false, ..k }).collect(),
        },
    ];
    let shell = SHELL_KEYS
        .iter()
        .map(|&(key, what)| {
            let ctrl = key != Key::Tab;
            ShellKey { key: key_label(system, Chord { key, mods: Mods { ctrl, ..Mods::default() } }), what }
        })
        .collect();
    Shortcuts { viewers, shell }
}
```

### The ☰ menu and the panels

Three things show in one view of the browser's own over the page
(`assets/chrome/popup.html`), one at a time (`Popup`): Linux's ☰ menu
(D180; the Mac's ☰ button opens no menu, `MenuButton`), and the two panels the menus open on both systems, Clear
Browsing Data… and Keyboard Shortcuts. The view is a trusted view of
the browser's own (D172), placed over the pages, which keep their places; it has the keyboard while open; a
press anywhere outside it, Escape, the window losing the keyboard, a
dialog or full screen close it. GTK's own menu (a `GtkMenu` or
`GtkPopover`, through tao's window) was the other way: it brings the
menu's keys with it, but draws in the theme's accent colour (Adwaita's
blue), not greys, would be placed over a web view from outside it, and
can't be read by the tests' hooks, which read our views' elements
(T9a's choice). The menu's keys are written in the view's page instead,
as in GTK 4's popover menus (GNOME's ☰ menus): Down and Up move among the
rows not greyed, Home and End to the ends, Return or Space chooses, Escape closes.
A submenu opens in place, in the same box, by a click on its row, or by
Right, Return or Space while its row has the keyboard; its first row is a
header, "‹ File", which goes back to the top level, as do Left and
Escape there (Escape at the top level closes the menu). The pointer over
a row gives it the keyboard. No transition slides it: GTK's is an
animation, and the page has no timers (the Agent's choice).

The panels are panels, not pages in a row of their own (as Chrome and
Firefox show their settings and help in a tab): a row's page would be a
new kind of viewer, saved in `navigator.toml`, a format that outlives
the change, for a list read for a moment and closed with Escape (T9a's
choice).

`Ui::open_popup` opens one, closing the suggestion
list (D216) (only one panel is open at a time; the right pane is no
panel: it floats as they do, but stays, closed only by the bell or by
Escape in it), and
says whether anything changed; `close_popup` closes it and says which
was open; `close_panels` closes whichever of the popup and the
suggestion list is open, and says whether one was. The
Settings window is no panel: none of these close it. The ☰ menu
opens at its top level, and closing it forgets the submenu it showed.

`open_submenu` shows a submenu of the ☰ menu (User Agent, a submenu of
Develop, among them), by its title, or the top level for `None`, and says whether that changed what is shown: only
while the menu is open and the submenu is shown there now (one with no
item for the active viewer's kind is hidden, `popup_state`; asked while
it is hidden, `shown_level` forgets it, so it doesn't open again when
the submenu comes back). Rust holds the level,
not the page alone, because the box is as tall as the level shown
(`menu_height`): main places the view anew when it changes.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Popup {
    Menu,
    ClearData,
    Shortcuts,
}

impl Popup {
    pub fn name(self) -> &'static str {
        match self {
            Popup::Menu => "menu",
            Popup::ClearData => "clear-data",
            Popup::Shortcuts => "shortcuts",
        }
    }
}

impl Ui {
    pub fn popup(&self) -> Option<Popup> {
        self.popup
    }

    pub fn open_popup(&mut self, popup: Popup) -> bool {
        let changed = self.popup != Some(popup);
        if changed {
            self.menu_level.set(None);
        }
        let suggest = self.close_suggest();
        self.popup = Some(popup);
        changed || suggest
    }

    pub fn close_popup(&mut self) -> Option<Popup> {
        self.menu_level.set(None);
        self.popup.take()
    }

    pub fn open_submenu(&mut self, title: Option<&str>) -> bool {
        if self.popup != Some(Popup::Menu) {
            return false;
        }
        let level = match title {
            None => None,
            Some(t) => match self.button_menu(System::Linux).0.into_iter().find(|s| s.title == t) {
                Some(s) => Some(s.title),
                None => return false,
            },
        };
        let changed = self.shown_level() != level;
        self.menu_level.set(level);
        changed
    }

    pub fn close_panels(&mut self) -> bool {
        let suggest = self.close_suggest();
        self.close_popup().is_some() || suggest
    }
}
```

Where each goes (`popup_panel`), for a window of this size, laid out as
the minimum for a smaller one, as everything else is. The ☰ menu drops
from its button, the one before the bell, the bar's last (the Human,
2026-12-04): `MENU_WIDTH`
wide, its right edge one button (`BUTTON_STEP`) and `BAR_INSET`
from the window's, its top the bar's bottom, and as tall as the level it
shows (`Ui::menu_height`), so a short submenu leaves no empty box below
it, as GTK 4's popover menus resize to their page. A level is
`MENU_PADDING` above and below, each row `MENU_ROW`, a `MENU_SEPARATOR`
for each line (`menu_box_height`; the page's CSS gives the same sizes):
the top level's rows are its submenus and its own items, with a line
after the submenus and between its own items' groups (Settings…, then
Quit); a submenu's are its header and its items, with a line
between its groups, a row opening a submenu of its own (Develop's User
Agent) counting as one. No line is drawn under a submenu's header: the
tallest level, View or History with every item one kind of page can
show (View's Edit/Preview toggle is a Markdown page's and its Open as
Table never is, `on_markdown`, so the two are never shown together),
header included, is then 264 px (`menu_level_heights`), as File is
with New Document and Open File…, which fits under the bar,
`BAR_INSET` kept below it, even at the minimum height, 320 px, so
the menu never scrolls (with a line, 273 px would not fit there; the
Agent's choice, flagged). The ☰ menu is Linux's, so its levels are
measured with Linux's items; whether an item applies is the same on both
systems. Clear Browsing
Data… and Keyboard Shortcuts are panels centred
across the window, `PANEL_GAP` below the bar, as a Mac sheet drops from
the top of its window: Clear `CLEAR_WIDTH` by `CLEAR_HEIGHT`, which fit
at the minimum size, and Shortcuts `SHORTCUTS_WIDTH` wide (narrower in a
narrow window, `PANEL_GAP` kept each side) and as tall as fits, up to
`SHORTCUTS_HEIGHT`, scrolling inside. `Ui::popup_place` is the open
one's place, if one is open.

```rust
pub const MENU_WIDTH: u32 = 300;
pub const MENU_ROW: u32 = 25;
pub const MENU_SEPARATOR: u32 = 9;
pub const MENU_PADDING: u32 = 6;
pub const PANEL_GAP: u32 = 12;
pub const CLEAR_WIDTH: u32 = 360;
pub const CLEAR_HEIGHT: u32 = 240;
pub const SHORTCUTS_WIDTH: u32 = 640;
pub const SHORTCUTS_HEIGHT: u32 = 720;

pub fn menu_box_height(rows: usize, separators: usize) -> u32 {
    2 * MENU_PADDING + rows as u32 * MENU_ROW + separators as u32 * MENU_SEPARATOR
}

pub fn menu_level_heights() -> Vec<(Option<&'static str>, u32)> {
    let level = |items: &[Option<Command>], markdown: bool| {
        let shown = |r: &Option<MenuRow>| match r {
            Some(MenuRow::Item(c)) => c.on_markdown().is_none_or(|m| m == markdown),
            _ => true,
        };
        let kept: Vec<Option<MenuRow>> = level_rows(items).into_iter().filter(shown).collect();
        let groups = kept.split(|i| i.is_none()).filter(|g| !g.is_empty()).count();
        menu_box_height(1 + kept.iter().flatten().count(), groups.saturating_sub(1))
    };
    let own = BUTTON_MENU_ITEMS.iter().flatten().count();
    let top = menu_box_height(BUTTON_MENU.len() + own, BUTTON_MENU_ITEMS.split(|i| i.is_none()).count());
    let subs = BUTTON_MENU.iter().flat_map(|(title, items)| {
        let nested = nested_menus(items).into_iter().map(|(t, commands)| (Some(t), menu_box_height(1 + commands.len(), 0)));
        std::iter::once((Some(*title), level(items, true).max(level(items, false)))).chain(nested)
    });
    std::iter::once((None, top)).chain(subs).collect()
}

pub fn popup_panel(popup: Popup, menu_height: u32, window_width: u32, window_height: u32) -> Rect {
    let (w, h) = (window_width.max(MIN_WIDTH), window_height.max(MIN_HEIGHT));
    let top = BAR_HEIGHT + PANEL_GAP;
    match popup {
        Popup::Menu => Rect { x: w - BAR_INSET - BUTTON_STEP - MENU_WIDTH, y: BAR_HEIGHT, width: MENU_WIDTH, height: menu_height },
        Popup::ClearData => Rect { x: (w - CLEAR_WIDTH) / 2, y: top, width: CLEAR_WIDTH, height: CLEAR_HEIGHT },
        Popup::Shortcuts => {
            let width = SHORTCUTS_WIDTH.min(w - 2 * PANEL_GAP);
            Rect { x: (w - width) / 2, y: top, width, height: SHORTCUTS_HEIGHT.min(h - BAR_HEIGHT - 2 * PANEL_GAP) }
        }
    }
}

impl Ui {
    pub fn popup_place(&self, window_width: u32, window_height: u32) -> Option<Rect> {
        self.popup.map(|p| popup_panel(p, self.menu_height(), window_width, window_height))
    }

    pub fn menu_height(&self) -> u32 {
        let (submenus, items) = self.button_menu(System::Linux);
        match self.shown_level().and_then(|t| submenus.iter().find(|s| s.title == t)) {
            Some(s) => menu_box_height(1 + s.groups.iter().map(Vec::len).sum::<usize>(), s.groups.len().saturating_sub(1)),
            None => {
                let top = submenus.iter().filter(|s| s.parent.is_none()).count();
                let own: usize = items.iter().map(Vec::len).sum();
                let lines = items.len().saturating_sub(1) + usize::from(top > 0 && !items.is_empty());
                menu_box_height(top + own, lines)
            }
        }
    }
}
```

What the view is sent (`Ui::popup_state`), nothing while none is open,
tagged by its `kind`:

- the ☰ menu (`button_menu`): the level shown (`level`, a submenu's
  title, or none for the top level); the submenus shown, each with its
  title, the submenu it is in (`parent`: none for one of the top level's,
  Develop for User Agent) and its groups of items; and the top level's
  own items, in their groups (Settings…; Quit). Each item has its
  command's name, its title as `menu_items` gives it now, and its key as
  the system writes it (`key_label`; none for an item without one),
  whether it applies now (`enabled`; greyed where it doesn't), and its
  mark (`checked`, for Disable Caches and the User Agent's items, none
  for the others). A row that opens a submenu of a submenu (Develop's
  User Agent) is an item with no command, naming that submenu
  (`submenu`), shown only while the submenu it opens is; its submenu's
  header goes back to the submenu it is in. Only the items for the
  active viewer's kind are sent (`MenuItemState::kind`, the Human,
  2026-12-05), from `menu_items`, the rule the Mac's menu bar greys by,
  so the two can't disagree. A group left with no item is dropped, so no
  line is doubled or left at an end; a submenu left with none is
  hidden, and a level naming a hidden submenu gives way to the top
  level, which is then as tall, and is forgotten (`shown_level`;
  `menu_level` is a `Cell` so this read can forget it).
  Main sends it again whenever the items' state changes while it is
  open, and places the view anew where its height changes;
- Clear Browsing Data…: which of history, cookies and cache start
  checked: all three, as Chrome's dialog starts (Firefox's starts with
  history and cache; Safari clears all three with no choice);
- Keyboard Shortcuts: `shortcuts`.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct MenuEntry {
    pub command: &'static str,
    pub title: &'static str,
    pub key: String,
    pub enabled: bool,
    pub checked: Option<bool>,
    pub submenu: Option<&'static str>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Submenu {
    pub title: &'static str,
    pub parent: Option<&'static str>,
    pub groups: Vec<Vec<MenuEntry>>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(tag = "kind", rename_all = "kebab-case")]
pub enum PopupState {
    Menu { level: Option<&'static str>, submenus: Vec<Submenu>, items: Vec<Vec<MenuEntry>> },
    ClearData { history: bool, cookies: bool, cache: bool },
    Shortcuts(Shortcuts),
}

impl Ui {
    pub fn button_menu(&self, system: System) -> (Vec<Submenu>, Vec<Vec<MenuEntry>>) {
        let items = self.menu_items(system);
        let entry = |command: Command| {
            items.iter().find(|i| i.command == command && i.kind).map(|i| MenuEntry {
                command: command.name(),
                title: i.title,
                key: chord(system, command).map(|k| key_label(system, k)).unwrap_or_default(),
                enabled: i.enabled,
                checked: i.checked,
                submenu: None,
            })
        };
        let opens = |title: &'static str| MenuEntry { command: "", title, key: String::new(), enabled: true, checked: None, submenu: Some(title) };
        let mut submenus = Vec::new();
        for &(title, entries) in BUTTON_MENU {
            let nested: Vec<Submenu> = nested_menus(entries)
                .into_iter()
                .map(|(t, commands)| {
                    let shown: Vec<MenuEntry> = commands.into_iter().filter_map(entry).collect();
                    Submenu { title: t, parent: Some(title), groups: if shown.is_empty() { vec![] } else { vec![shown] } }
                })
                .filter(|s| !s.groups.is_empty())
                .collect();
            let groups: Vec<Vec<MenuEntry>> = level_rows(entries)
                .split(|r| r.is_none())
                .map(|g| {
                    g.iter()
                        .flatten()
                        .filter_map(|row| match *row {
                            MenuRow::Item(c) => entry(c),
                            MenuRow::Opens(t) => nested.iter().any(|n| n.title == t).then(|| opens(t)),
                        })
                        .collect::<Vec<_>>()
                })
                .filter(|g| !g.is_empty())
                .collect();
            if !groups.is_empty() {
                submenus.push(Submenu { title, parent: None, groups });
                submenus.extend(nested);
            }
        }
        let own = BUTTON_MENU_ITEMS
            .split(|e| e.is_none())
            .map(|g| g.iter().flatten().filter_map(|&c| entry(c)).collect::<Vec<_>>())
            .filter(|g| !g.is_empty())
            .collect();
        (submenus, own)
    }

    fn shown_level(&self) -> Option<&'static str> {
        let level = self.menu_level.get()?;
        let shown = self.button_menu(System::Linux).0.iter().any(|s| s.title == level);
        if !shown {
            self.menu_level.set(None);
        }
        shown.then_some(level)
    }

    pub fn popup_state(&self, system: System) -> Option<PopupState> {
        Some(match self.popup? {
            Popup::Menu => {
                let (submenus, items) = self.button_menu(system);
                PopupState::Menu { level: self.shown_level(), submenus, items }
            }
            Popup::ClearData => PopupState::ClearData { history: true, cookies: true, cache: true },
            Popup::Shortcuts => PopupState::Shortcuts(shortcuts(system, self.settings.develop)),
        })
    }
}
```

The view's messages are its own (`PopupMessage`), parsed as every
trusted view's are (D7): it may say its page is `ready`, ask to `close`
(Escape at the menu's top level, Cancel, the shortcuts' Close), choose a
menu item (`command`, naming a command by its name, read back as the
command while the message is parsed, so main gets only a command there
is), ask to show a level of the ☰ menu (`submenu`, naming a submenu of
`BUTTON_MENU`, or a submenu of one of its menus (User Agent,
`nested_menus`), by its title, read back as that title, or `null` for the
top level; the field is required: `SubmenuTitle` names the title's
type, `&'static str`, so that serde doesn't take the field as borrowed
from the message), or ask to
`clear` the choices checked (`history`, `cookies` and `cache`, each
given), or say it is laid out for the state it was sent last, at the
size it was told (`laid-out`, with that state's number, `seq`), so main
shows the view only then (`main.md`, "The popup"). Main acts on a
`command` only where its item is in the menu and applies
(`menu_applies`), so a message can't do what the menu greys or hides,
and on a `submenu` only through `open_submenu`, which shows only a
submenu shown now.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum PopupMessage {
    Ready {},
    Close {},
    Command {
        #[serde(deserialize_with = "command_by_name")]
        command: Command,
    },
    Submenu {
        #[serde(deserialize_with = "submenu_by_title")]
        menu: Option<SubmenuTitle>,
    },
    Clear { history: bool, cookies: bool, cache: bool },
    LaidOut { seq: u64 },
}

fn command_by_name<'de, D: serde::Deserializer<'de>>(de: D) -> Result<Command, D::Error> {
    let name = String::deserialize(de)?;
    Command::from_name(&name).ok_or_else(|| serde::de::Error::custom("not a command"))
}

pub type SubmenuTitle = &'static str;

fn submenu_by_title<'de, D: serde::Deserializer<'de>>(de: D) -> Result<Option<SubmenuTitle>, D::Error> {
    let titles = BUTTON_MENU
        .iter()
        .flat_map(|&(t, entries)| std::iter::once(t).chain(nested_menus(entries).into_iter().map(|(n, _)| n)));
    match Option::<String>::deserialize(de)? {
        None => Ok(None),
        Some(title) => match titles.into_iter().find(|t| *t == title) {
            Some(t) => Ok(Some(t)),
            None => Err(serde::de::Error::custom("not a submenu")),
        },
    }
}

pub fn parse_popup(raw: &str) -> Option<PopupMessage> {
    parse_within(raw, MAX_MESSAGE_BYTES)
}
```

## Find, zoom and printing

Find in page, zoom and printing are WebKit's own (D139): the engine
finds, highlights, zooms and prints, and the system shows its print
dialog. What is here is the pure part: the zoom's steps and each page's
level, the find bar's state and place, and its messages. Main acts on the
commands (`main.md`, "Find, zoom and printing"); each platform asks its
engine (`linux.md` and `macos.md`, "Find, zoom and printing").

### Zoom

The zoom steps through the levels Chrome and Safari step through, from
half to three times (Chrome goes further, to a quarter and five times;
Safari stops at three), and stops at either end. Actual Size goes back to
the default, the setting `Ui::settings.zoom`: `DEFAULT_ZOOM`, actual size, unless the
user's Default zoom setting (D180, T9b; "The settings") sets another of
the levels. A page not zoomed is at the default. `next_zoom` is the level a zoom command gives from a
level: the first level above it, or below it, or the default; any other
command leaves it.

```rust
pub const ZOOM_LEVELS: [f64; 13] = [0.5, 0.67, 0.75, 0.8, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0];
pub const DEFAULT_ZOOM: f64 = 1.0;

pub fn next_zoom(level: f64, command: Command, default: f64) -> f64 {
    const CLOSE: f64 = 1e-9;
    let (least, most) = (ZOOM_LEVELS[0], ZOOM_LEVELS[ZOOM_LEVELS.len() - 1]);
    match command {
        Command::ZoomIn => ZOOM_LEVELS.into_iter().find(|&l| l > level + CLOSE).unwrap_or(most.max(level)),
        Command::ZoomOut => ZOOM_LEVELS.into_iter().rev().find(|&l| l < level - CLOSE).unwrap_or(least.min(level)),
        Command::ActualSize => default,
        _ => level,
    }
}
```

Each web page has its own level (per page view, as T5's plan says "per
row"), held on the page (`Page::zoom`) and so saved with it in the file,
and back after a relaunch (the Human's ruling of 2026-11-24; D180's
Default zoom, under "The settings", is the level a new page starts at).
It goes with the page: a page closed takes it, and one that becomes the
launcher (Home) or a terminal is made anew without it, so the next web
page in its place starts at the default. A page at the default holds no
level, so a new default reaches it.

`zoom` steps a page's level and gives the new level if it changed;
`zoom_of` is a page's level. Only a web page is zoomed
(`Navigator::set_zoom`, which says whether it holds the page): for any
other page, or an id the navigator doesn't hold, `zoom` changes nothing.

```rust
impl Ui {
    pub fn zoom_of(&self, page: &str) -> f64 {
        self.rows.page(page).and_then(|p| p.zoom).unwrap_or(self.settings.zoom)
    }

    pub fn zoom(&mut self, page: &str, command: Command) -> Option<f64> {
        let now = self.zoom_of(page);
        let next = next_zoom(now, command, self.settings.zoom);
        let level = (next != self.settings.zoom).then_some(next);
        (next != now && self.rows.set_zoom(page, level)).then_some(next)
    }
}

impl Navigator {
    pub fn set_zoom(&mut self, id: &str, zoom: Option<f64>) -> bool {
        match self.page_mut(id) {
            Some(p) if p.kind == Kind::Page => {
                p.zoom = zoom;
                true
            }
            _ => false,
        }
    }
}
```

### The find bar

The find bar is the browsers' find bar (Chrome's, Firefox's, Epiphany's
on Linux): a field, what was found, Previous, Next and Close, in a
trusted view of its own (`assets/chrome/find.html`), over the top right
of the page it finds in, hanging from the bar as the ☰ menu does,
so the page isn't moved. It is `FIND_WIDTH` wide, less on a page
too narrow for it, keeping `FIND_INSET` from the page's right edge (and
its left), and `FIND_HEIGHT` tall; on a page too narrow for any, it has
no width, `FIND_INSET` left of the page's right edge, or at the window's
left edge where that is less than `FIND_INSET` from it. `find_bar` is its
place over a page's.

```rust
pub const FIND_WIDTH: u32 = 360;
pub const FIND_HEIGHT: u32 = 40;
pub const FIND_INSET: u32 = 8;

pub fn find_bar(page: Rect) -> Rect {
    let width = FIND_WIDTH.min(page.width.saturating_sub(2 * FIND_INSET));
    let x = (page.x + page.width).saturating_sub(FIND_INSET + width);
    Rect { x, y: page.y, width, height: FIND_HEIGHT }
}
```

The right pane floats over the right edge of the page area (the
Human, 2026-12-04), where the find bar of the page under it would be.
So while the pane is open and would cover the bar (`notices`, the
pane's place), the bar is placed by the same rule over the part of the
page left of the pane: `FIND_INSET` in from the pane's left edge, its
width kept, less where that part is too narrow for it, so the whole bar
shows beside the pane. A page with no room left of the pane for any of
the bar (wholly under the pane, or as good as) keeps the bar in its
own place, which is over the pane: the bar is raised above the pane
(`main.md`, "Arranging the views"), so it still shows. `find_bar_beside`
is the bar's place over a page's, with the pane where it is.

```rust
pub fn find_bar_beside(page: Rect, notices: Option<Rect>) -> Rect {
    let over = find_bar(page);
    let covered = |n: &Rect| over.x < n.x + n.width && n.x < over.x + over.width;
    let Some(n) = notices.filter(covered) else { return over };
    let beside = find_bar(Rect { width: n.x.saturating_sub(page.x), ..page });
    if beside.width > 0 { beside } else { over }
}
```

It is open for one page, the active viewer, as a browser's find bar
belongs to its tab, and for that page's view, whose engine finds
(`view`, the view's generation; review round 1, F): `open` opens it for
a page's view (true if that changed anything); `close` closes it, giving
the page it was for, whose find the engine then ends; `page` is that
page while it is open. It has the
keyboard when it opens, and keeps it through arrangements, until a press
elsewhere takes it (`set_keyboard`), as the field of a browser's find bar
does. Its `state` is what was searched and what the engine answered; the
text is kept when it closes, and searched again when it opens, as in
Chrome.

```rust
#[derive(Debug, Default)]
pub struct FindBar {
    page: Option<(String, u64)>,
    keyboard: bool,
    pub state: FindState,
}

impl FindBar {
    pub fn open(&mut self, page: &str, view: u64) -> bool {
        self.keyboard = true;
        let changed = self.page.as_ref() != Some(&(page.to_string(), view));
        self.page = Some((page.to_string(), view));
        changed
    }

    pub fn close(&mut self) -> Option<String> {
        self.keyboard = false;
        self.page.take().map(|(page, _)| page)
    }

    pub fn page(&self) -> Option<&str> {
        self.page.as_ref().map(|(page, _)| page.as_str())
    }

    pub fn view(&self) -> Option<u64> {
        self.page.as_ref().map(|&(_, view)| view)
    }

    pub fn keyboard(&self) -> bool {
        self.keyboard && self.page.is_some()
    }

    pub fn set_keyboard(&mut self, keyboard: bool) {
        self.keyboard = keyboard;
    }
}
```

`follow_find` closes the bar once the active viewer is no longer its
page (another page focused, another row, the page closed), giving the
page it was for; main calls it as it arranges the views.

```rust
impl Ui {
    pub fn follow_find(&mut self) -> Option<String> {
        let focused = self.rows.focused_page().map(|p| p.id.clone());
        match self.find.page() {
            Some(p) if Some(p) != focused.as_deref() => self.find.close(),
            _ => None,
        }
    }
}
```

What the engine answered. WebKit answers each find it is asked for once,
in the order asked (`FindController::findString`: one `DidFindString`
or `DidFailToFindString`), and each count once (`DidCountStringMatches`).
Each answer here names the text the engine was finding (`FindAnswer`):
`Found`, for a search or a move to the next or the previous match,
whether a match was found; `Counted`, how many matches there are, where the engine counts (WebKitGTK does, up to
`MAX_FIND_MATCHES`; past it WebKit answers `kWKMoreThanMaximumMatchCount`,
`u32::MAX`; WKWebView's public find gives no count). An answer
naming a text since replaced (the user typed on) is dropped. On macOS
each answer names the text it was for; on Linux it names the engine's
current text (WebKitGTK's answers say nothing of which search they
answer), so a late answer for an earlier text can show briefly, until
the newest search's own answers (which come last) replace it.

```rust
pub const MAX_FIND_MATCHES: u32 = 1000;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum FindAnswer {
    Found { text: String, found: bool },
    Counted { text: String, count: u32 },
}
```

The bar's state is the text searched and what the engine answered for
it: whether it found a match, and how many there are. The bar says how
many, not which of them the page shows ("3 matches", not "2 of 3";
review round 1, A and E). Neither engine says which match is current
(WebKitGTK's `found-text` gives a count only; WebKit keeps an index
inside, `m_foundStringMatchIndex`, which the GTK API doesn't give), and
a place counted here from the engine's answers didn't stay true: WebKit
moves the page's selection by itself (seen in round 1: shortly after
the page loses the keyboard to the find bar, a caret the page had is put
back, or the match collapses to its end), and the next move then starts
from there, while a count of moves said otherwise; a listener on the
page's selection caught some of these and not all, since a move and the
engine's next find can both come before the page's `selectionchange`.
So the bar says only what the engine says. The page shows which match
is current: the engine selects it and scrolls to it. `status` is what
the bar says: nothing with no text, before the engine has answered, or
with a match and no count (the Mac); "No matches"; "1 match", "n
matches"; "More than 1000 matches".

```rust
#[derive(Debug, Default, Clone, PartialEq, Eq)]
pub struct FindState {
    text: String,
    found: Option<bool>,
    count: Option<u32>,
}

impl FindState {
    pub fn search(&mut self, text: &str) {
        *self = FindState { text: text.to_string(), found: None, count: None };
    }

    pub fn text(&self) -> &str {
        &self.text
    }

    pub fn answer(&mut self, answer: FindAnswer) {
        match answer {
            FindAnswer::Counted { text, count } if text == self.text => self.count = Some(count),
            FindAnswer::Found { text, found } if text == self.text => self.found = Some(found),
            _ => {}
        }
    }

    pub fn status(&self) -> String {
        if self.text.is_empty() {
            return String::new();
        }
        match (self.found, self.count) {
            (Some(false), _) | (_, Some(0)) => "No matches".to_string(),
            (Some(true), Some(n)) if n > MAX_FIND_MATCHES => format!("More than {MAX_FIND_MATCHES} matches"),
            (Some(true), Some(1)) => "1 match".to_string(),
            (Some(true), Some(n)) => format!("{n} matches"),
            _ => String::new(),
        }
    }
}
```

What the find bar's page is sent (`window.mako.find`): the text, what
the bar says, and whether its field is to be set to the text (`fill`).
The field is the user's while they type: each change is sent as a search,
and the state sent back for it can come after the next key has changed
the field (a busy machine: the field said "app", a late "ap" put it back,
and "apple" was found as "aple"). So the field is set only where the text
comes from elsewhere than the field (Use Selection for Find, or the bar's
page new and asking for its state); every other state sent leaves it
as the user has it. Strings and a flag, so it can't fail to serialize.

```rust
#[derive(Debug, Serialize)]
pub struct FindView {
    pub text: String,
    pub status: String,
    pub fill: bool,
}

impl FindState {
    pub fn view(&self, fill: bool) -> FindView {
        FindView { text: self.text.clone(), status: self.status(), fill }
    }
}
```

The find bar's messages are its own: it may say it is ready, `search` for
its field's text as the user types (empty when the field is emptied),
ask for the `next` or `previous` match, or `close`. It can't send the
bar's or anyone else's. Read within the same 16 KiB as the bar's.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum FindMessage {
    Ready {},
    Search { text: String },
    Next {},
    Previous {},
    Close {},
}

pub fn parse_find(raw: &str) -> Option<FindMessage> {
    parse_within(raw, MAX_MESSAGE_BYTES)
}
```

## The clock

The browser reads a clock only to know the time, never to wait on it
(D57), and every read is here, in this one small item, so that a
wait can't be written with a clock read anywhere else
(`tests/no_timers.rs` checks it, and lists the few functions that call
these reads). `unix_nanos` and `unix_secs` are wall-clock stamps since the
Unix epoch (0 for a clock set before it), for file names and the test log.

```rust
pub struct Clock;
```

```rust
impl Clock {
    pub fn unix_nanos() -> u128 {
        std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_nanos())
    }

    pub fn unix_secs() -> f64 {
        std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0.0, |d| d.as_secs_f64())
    }
}
```

## A dialog's text

A page's dialog (an alert, a confirm, a prompt, and the realm of an HTTP
sign-in box) shows the page's words, and a page chooses how many, and a
prompt's field starts with the page's default text. Laying out a huge
one freezes the whole browser while it lasts: a 1 MB alert took about 2
minutes in our own box on Linux, and about 4 in WebKit's (M5's Q20). So
a dialog's message, a sign-in's realm and a prompt's default text each
show at most `DIALOG_TEXT_MAX` characters, 2,000, then "…" (M5's Q34
and Q38, as the Human ruled them). Chromium uses 2,000 too, except on
Linux and the other POSIX systems that aren't Apple's, where it shows at
most 32 rows of 132 columns; we use Chromium's 2,000 on every system, as
one rule. A prompt answered OK gives the page its field as shown, so a
default text left as it was comes back cut. `dialog_text` is the one rule, on both systems,
applied where each takes the page's words from WebKit: on Linux the
message and the default text (`script_asked`) and the realm
(`sign_in_asked`, both in `wrapper/linux.md`); on macOS the same three,
through `capped` (`wrapper/macos.md`), which hands it the start of the
`NSString`. `dialog_text` cuts at a character (a Unicode scalar value),
never inside one. A combining mark can still be parted from the letter
before it at the cut; at 2,000 characters that is harmless.

```rust
pub const DIALOG_TEXT_MAX: usize = 2_000;
```

```rust
pub fn dialog_text(text: &str) -> String {
    match text.char_indices().nth(DIALOG_TEXT_MAX) {
        Some((cut, _)) => format!("{}…", &text[..cut]),
        None => text.to_string(),
    }
}
```

## A dialog's lines

GTK's text view, which shows a dialog's words on Linux (`words_area` in
`wrapper/linux.md`), lays each of its lines out as one piece of work on
the main thread, and that work grows faster than the line: what freezes
the browser is the longest stretch of the page's words with no line
break, not their total. Before this, one unbroken 2,000-character word
stalled the browser 456 ms (median of five; 559 ms the worst). The same
2,000 characters in short lines, which are never broken, took 7.9 ms
(median of all 60 runs measured, at normal load and under a CPU hog);
one run took 21.0 ms, over a 16 ms frame, and the other 59 took 16.0 ms
or less (`docs/measurements/measurements-m5-dialog-text.md`). So before the words go
in the view, `dialog_lines` breaks every stretch longer than
`DIALOG_LINE_MAX` characters into lines of at most that many, and leaves
shorter stretches, and the page's own line breaks, as they are. A line ends where a text
view's does: at `\n`, `\r` (so at `\r\n` too) and the paragraph
separator, U+2029; the line separator, U+2028, breaks the line GTK draws
but not the line it lays out, so it doesn't end one here. The breaks are
added after the cap (`dialog_text`), so they are not counted in it, and
they are only for showing: they are added at the view, never to the text
a prompt's field holds, which is one line (a `GtkEntry`) and is given
back to the page. macOS shows the words in a wrapping label, not a text
view, and doesn't use this.

Each line ends after the last space (U+0020) or `/` that fits on it, so
prose and addresses break between their words and their parts, as the
view's own wrapping would. Only a line with neither is broken at exactly
`DIALOG_LINE_MAX` characters, on a character (a Unicode scalar value):
that can part a letter from a combining mark after it, or an emoji from
its skin tone, which is what Chromium does in its own dialogs on Linux
(`ElideRectangleString`, which steps by code point). A line is never
longer than `DIALOG_LINE_MAX`.

```rust
pub const DIALOG_LINE_MAX: usize = 100;
```

`dialog_lines` walks the words once, counting the characters on the
current line and keeping where it could end: just after its last space or
`/`, and how many characters that leaves on it. When the line is full and
another character comes that doesn't end it, the line ends there, and
what follows that point starts the next line; with no such point, the
line ends where it is.

```rust
pub fn dialog_lines(text: &str) -> String {
    let mut shown = String::with_capacity(text.len() + text.len() / DIALOG_LINE_MAX + 1);
    let mut on_line = 0;
    let mut end: Option<(usize, usize)> = None;
    for c in text.chars() {
        if matches!(c, '\n' | '\r' | '\u{2029}') {
            shown.push(c);
            on_line = 0;
            end = None;
            continue;
        }
        if on_line == DIALOG_LINE_MAX {
            let (at, kept) = end.unwrap_or((shown.len(), on_line));
            shown.insert(at, '\n');
            on_line -= kept;
            end = None;
        }
        shown.push(c);
        on_line += 1;
        if matches!(c, ' ' | '/') {
            end = Some((shown.len(), on_line));
        }
    }
    shown
}
```

