# UI: tests

The tests of the UI part (`ui.md`), in the order of its sections: the
navigator, the address field, the layout, the messages, the state sent to
the views, the UI's state, the user's navigation, the file, the history
of trusted visits (written before its code, M5 part 2 T6), and the trust
switch (written before its code, M4 T17), with the downloads list and a
dialog's text after them, and the favorites (M6 T16) last. They are
the body of the `tests` module inside `ui`, so `super::*` is the UI module,
private items included.

```rust
use super::*;
use crate::viewer::{parse_terminal, TerminalMessage};
```

Several tests compare sets of ids.

```rust
use std::collections::HashSet;
```

## The navigator

These tests check the rules set out in the navigator section of `ui.md`,
one or a few tests per rule: rows of one, two or three pages (D177), the
selection, the focus, New, a typed URL, moving rows, moving a page within
its row (D178), into another row or out into a new one (D179), sections
(made, named, collapsed, moved and deleted, and rows moved into and out
of them), Next and Previous row past collapsed sections, closing, ids, and
unknown ids. A test then applies a few thousand random operations and
checks the model's invariants after each. The last group checks the
titles and URLs pages report.

The names they use: a row's pages are `pages`, in order, first on the
left; the focus is a place in the row, 0 the leftmost (`click(at)`,
`focus_at`); `move_page(page, row, at)` reorders a row or joins another;
`move_out(page, to)` and `move_row(row, to)` take an index among all the
rows, as the pane counts them, and `move_out_to` and `move_row_to` a
section, or none for the list, and a place there.

### Fixtures

`page` makes a page whose title is its id; a web page gets a URL, a terminal
and a launcher none.

```rust
fn page(id: &str, kind: Kind) -> Page {
    let url = match kind {
        Kind::Page => format!("https://{id}.example/"),
        Kind::Terminal | Kind::Launcher => String::new(),
    };
    Page { id: id.to_string(), title: id.to_string(), url, kind, zoom: None }
}
```

`row_with` makes a row of the pages given, in order, evenly split; `row`
makes one of one page, or two, which most tests need; `section` makes an
open section of the rows given, and `loose` a loose row, as items of the
list.

```rust
fn row_with(id: &str, pages: Vec<Page>) -> Row {
    Row { id: id.to_string(), dividers: Vec::new(), pages }
}
```

```rust
fn row(id: &str, left: Page, right: Option<Page>) -> Row {
    row_with(id, std::iter::once(left).chain(right).collect())
}
```

```rust
fn section(id: &str, name: &str, rows: Vec<Row>) -> Item {
    Item::Section(Section { id: id.to_string(), name: name.to_string(), collapsed: false, rows })
}

fn loose(r: Row) -> Item {
    Item::Row(r)
}
```

Most tests start from the same four rows:

| Row  | Section        | Left           | Right    |
|------|----------------|----------------|----------|
| `r1` |                | `p1`, terminal |          |
| `r4` |                | `p2`, page     |          |
| `r2` | `s1`, `Local`  | `e1`, page     | `e2`, page |
| `r3` | `s1`, `Local`  | `e3`, page     |          |

So there is a pair, loose rows and rows in a section, and a terminal. The
ids mix the forms a counter might produce (`e1`, `p1`, `r1`), so a new id
that merely continues a counter would collide with one of them.

```rust
fn sample_items() -> Vec<Item> {
    vec![
        loose(row("r1", page("p1", Kind::Terminal), None)),
        loose(row("r4", page("p2", Kind::Page), None)),
        section(
            "s1",
            "Local",
            vec![row("r2", page("e1", Kind::Page), Some(page("e2", Kind::Page))), row("r3", page("e3", Kind::Page), None)],
        ),
    ]
}
```

`sample` is a navigator holding those items, made as the file makes one
(`from_items`).

```rust
fn sample() -> Navigator {
    Navigator::from_items(sample_items())
}
```

The tests of rows of three (D177) start from these, all web pages:

| Row  | Section       | Pages              |
|------|---------------|--------------------|
| `t1` |               | `a1`, `a2`, `a3`   |
| `t2` |               | `b1`               |
| `t3` |               | `c1`, `c2`         |
| `t4` | `s2`, `Local` | `d1`               |

So there is a full row, a row with room for two more, one with room for
one, and a row in a section.

```rust
fn three_items() -> Vec<Item> {
    let pages = |ids: &[&str]| ids.iter().map(|id| page(id, Kind::Page)).collect();
    vec![
        loose(row_with("t1", pages(&["a1", "a2", "a3"]))),
        loose(row_with("t2", pages(&["b1"]))),
        loose(row_with("t3", pages(&["c1", "c2"]))),
        section("s2", "Local", vec![row_with("t4", pages(&["d1"]))]),
    ]
}
```

```rust
fn three() -> Navigator {
    Navigator::from_items(three_items())
}
```

`shape` is the rows as their ids and their pages' ids, in order, which is
what most of those tests compare.

```rust
fn shape(n: &Navigator) -> Vec<(String, Vec<String>)> {
    n.rows().iter().map(|r| (r.id.clone(), page_ids(r))).collect()
}
```

`want` writes a shape out by hand, given as `Shape`: each row's id and
its pages' ids.

```rust
type Shape<'a> = &'a [(&'a str, &'a [&'a str])];
```

```rust
fn want(rows: Shape) -> Vec<(String, Vec<String>)> {
    rows.iter().map(|(r, ps)| (r.to_string(), ps.iter().map(|p| p.to_string()).collect())).collect()
}
```

Small helpers: the row ids in order, a row's page ids, a row by id, and the
focused page's id.

```rust
fn row_ids(n: &Navigator) -> Vec<String> {
    n.rows().iter().map(|r| r.id.clone()).collect()
}
```

```rust
fn page_ids(r: &Row) -> Vec<String> {
    r.pages.iter().map(|p| p.id.clone()).collect()
}
```

```rust
fn get<'a>(n: &'a Navigator, id: &str) -> &'a Row {
    n.rows().into_iter().find(|r| r.id == id).unwrap_or_else(|| panic!("no row {id}"))
}
```

```rust
fn focused(n: &Navigator) -> Option<String> {
    n.focused_page().map(|p| p.id.clone())
}
```

`row_in` is a row of a list of items, by id, to change it in a list a
test expects; `section_of` is the id of the section a row is in, or none
for a loose row.

```rust
fn row_in<'a>(items: &'a mut [Item], id: &str) -> &'a mut Row {
    items.iter_mut().flat_map(Item::rows_mut).find(|r| r.id == id).unwrap_or_else(|| panic!("no row {id}"))
}

fn section_of(n: &Navigator, row: &str) -> Option<String> {
    n.items().iter().find(|i| i.rows().iter().any(|r| r.id == row)).and_then(|i| match i {
        Item::Section(s) => Some(s.id.clone()),
        Item::Row(_) => None,
    })
}
```

`focus` gives the place that has the focus, 0 being the row's first page,
or 0 with nothing selected. The navigator doesn't show the place, only the
focused page; the tests read the place through the private `focus_at` so
that they can check it always names a page of the row: a single page is
the whole row, so a single row's focus is always 0.

```rust
fn focus(n: &Navigator) -> usize {
    n.focus_at().map_or(0, |(_, at)| at)
}
```

A snapshot of everything observable, for checking that an operation changed
nothing. The focused place is included only when a row is selected, since it
means nothing otherwise.

```rust
#[derive(Debug, PartialEq)]
struct Snapshot {
    items: Vec<Item>,
    selected: Option<String>,
    focus: Option<usize>,
    focused: Option<String>,
}
```

`snap` takes it.

```rust
fn snap(n: &Navigator) -> Snapshot {
    let selected = n.selected().map(str::to_string);
    let focus = selected.as_ref().map(|_| focus(n));
    Snapshot { items: n.items().to_vec(), selected, focus, focused: focused(n) }
}
```

### A row holds one, two or three pages, never more (D177)

A row's pages are a list, so its type no longer stops a fourth page or
none: the operations must. Moving a page into the full row `t1`, at each of
its places and past them, is refused and changes nothing; so is moving one
into `t3` once it is full. Page and row are both loose, so the full
row is the only reason. As a positive control, moving a page into the pair
`t3` succeeds, making a row of three, and the full row still takes a
reorder of its own pages (D178). This fails if `move_page` stops checking
that the row it joins has room, or if `MAX_PAGES` isn't 3.

```rust
#[test]
fn a_row_never_holds_more_than_three_pages() {
    assert_eq!(MAX_PAGES, 3);
    let mut n = three();
    let before = snap(&n);
    for at in 0..=4 {
        assert!(!n.move_page("b1", "t1", at), "into the full row at {at}");
        assert!(!n.move_page("c2", "t1", at), "from a pair into the full row at {at}");
    }
    assert_eq!(snap(&n), before);

    assert!(n.move_page("b1", "t3", 2));
    assert_eq!(page_ids(get(&n, "t3")), ["c1", "c2", "b1"]);
    let before = snap(&n);
    for at in 0..=3 {
        assert!(!n.move_page("a1", "t3", at), "into t3, now full, at {at}");
    }
    assert_eq!(snap(&n), before);
    assert!(n.move_page("a1", "t1", 2), "control: a full row reorders its own pages");
    for r in n.rows() {
        assert!((1..=MAX_PAGES).contains(&r.pages.len()), "{} holds {:?}", r.id, page_ids(r));
    }
}
```

### At most one row is selected

A new navigator and one made from items have nothing selected (D54), and
the latter keeps its rows as given (so does one read from a file, which
holds no selection, under "The file"). With nothing selected, `focus` is 0.
`select` of a known row selects it, and selecting another replaces it; an
unknown row returns false and leaves the selection alone. This fails if a
navigator starts with a row selected, or if `select` accepts an unknown row
or doesn't replace the selection.

```rust
#[test]
fn selection_is_one_row_or_none() {
    let n = Navigator::new();
    assert!(n.rows().is_empty());
    assert_eq!(n.selected(), None);
    assert_eq!(focus(&n), 0);
    assert!(n.focused_page().is_none());

    let mut n = sample();
    assert_eq!(n.items(), sample_items().as_slice());
    assert_eq!(n.selected(), None);
    assert_eq!(focus(&n), 0);
    assert!(n.focused_page().is_none());

    assert!(n.select("r2"));
    assert_eq!(n.selected(), Some("r2"));
    assert!(n.select("r3"));
    assert_eq!(n.selected(), Some("r3"));
    assert!(!n.select("r9"));
    assert_eq!(n.selected(), Some("r3"));
}
```

### What is shown

`shown` is the selected row's pages, in order: nothing with nothing
selected, one page for a single row, two for a pair, three for a full row.
This fails if `shown` gives anything else.

```rust
#[test]
fn shown_is_the_selected_rows_pages() {
    let mut n = sample();
    assert!(n.shown().is_empty());
    n.select("r3");
    assert_eq!(n.shown(), ["e3"]);
    n.select("r2");
    assert_eq!(n.shown(), ["e1", "e2"]);
    let mut n = three();
    n.select("t1");
    assert_eq!(n.shown(), ["a1", "a2", "a3"]);
}
```

### The focus

The focus is a place in the selected row, the page clicked last (D38, made
a place for rows of three). A single page is the whole row: whichever
place a click names, its only page is focused, and `focus` stays 0. No
hidden place is kept for a single row, so nothing remembered there can
decide the focus later. This fails if `click` keeps a place past the row's
last page.

```rust
#[test]
fn a_single_page_is_the_whole_row() {
    let mut n = sample();
    assert!(n.select("r1"));
    assert_eq!(focused(&n).as_deref(), Some("p1"));
    for at in [1, 2, 0] {
        n.click(at);
        assert_eq!(focus(&n), 0, "clicked {at}");
        assert_eq!(focused(&n).as_deref(), Some("p1"), "clicked {at}");
    }
}
```

When one page of the selected pair closes, the row left is a single row, so
the focus is 0 and on the page left, whichever page was clicked and
whichever closed. This fails if closing leaves the focus on a place the row
no longer has.

```rust
#[test]
fn closing_half_of_the_selected_pair_leaves_the_focus_on_the_page_left() {
    for (closing, staying) in [("e1", "e2"), ("e2", "e1")] {
        for clicked in [0, 1] {
            let mut n = sample();
            assert!(n.select("r2"));
            n.click(clicked);
            assert!(n.close(closing));
            assert_eq!(focus(&n), 0, "{closing} closed, {clicked} clicked");
            assert_eq!(focused(&n).as_deref(), Some(staying), "{closing} closed, {clicked} clicked");
        }
    }
}
```

Moving a page into the selected row, single or a pair, focuses the moved
page, at whichever place it lands, as pairing did. A click beforehand makes
no difference: each place clicked, before each place dropped, is a case a
remembered place would get wrong. This fails if joining keeps the old focus
instead of moving it to the moved page.

```rust
#[test]
fn joining_the_selected_row_focuses_the_moved_page() {
    for (into, size) in [("t2", 1), ("t3", 2)] {
        for at in 0..=size {
            for clicked in 0..size {
                let mut n = three();
                assert!(n.select(into));
                n.click(clicked);
                assert!(n.move_page("a2", into, at));
                let case = format!("into {into} at {at}, {clicked} clicked");
                assert_eq!(n.selected(), Some(into), "{case}");
                assert_eq!(focus(&n), at, "{case}");
                assert_eq!(focused(&n).as_deref(), Some("a2"), "{case}");
            }
        }
    }
}
```

In a pair and in a row of three, a click moves the focus to the page
clicked, and back; a click past the last page focuses the last. This fails
if `click` stops moving the focus, or a click past the end leaves the focus
on no page.

```rust
#[test]
fn a_click_moves_the_focus() {
    let mut n = sample();
    assert!(n.select("r2"));
    assert_eq!(focus(&n), 0);
    assert_eq!(focused(&n).as_deref(), Some("e1"));
    n.click(1);
    assert_eq!(focus(&n), 1);
    assert_eq!(focused(&n).as_deref(), Some("e2"));
    n.click(0);
    assert_eq!(focus(&n), 0);
    assert_eq!(focused(&n).as_deref(), Some("e1"));

    let mut n = three();
    assert!(n.select("t1"));
    for (at, page) in [(2, "a3"), (1, "a2"), (0, "a1"), (2, "a3")] {
        n.click(at);
        assert_eq!((focus(&n), focused(&n).as_deref()), (at, Some(page)), "clicked {at}");
    }
    n.click(7);
    assert_eq!((focus(&n), focused(&n).as_deref()), (2, Some("a3")), "clicked past the last page");
}
```

Selecting another row puts the focus on its first page, including when
coming back to a row whose second or third page had the focus. The control
is that the focus was elsewhere before. This fails if a row remembers its
focus across a change of selection.

```rust
#[test]
fn selecting_another_row_focuses_its_first_page() {
    let mut n = sample();
    assert!(n.select("r2"));
    n.click(1);
    assert_eq!(focus(&n), 1);
    assert!(n.select("r4"));
    assert_eq!(focus(&n), 0);
    assert_eq!(focused(&n).as_deref(), Some("p2"));
    assert!(n.select("r2"));
    assert_eq!(focus(&n), 0);
    assert_eq!(focused(&n).as_deref(), Some("e1"));

    let mut n = three();
    assert!(n.select("t1"));
    n.click(2);
    assert!(n.select("t3") && n.select("t1"));
    assert_eq!((focus(&n), focused(&n).as_deref()), (0, Some("a1")));
}
```

### A pill's click (D176, F14)

A click on a page's pill in the pane makes that page the active viewer:
its row is selected and the focus is on that page's place
(`select_page`), whichever page of a row of one, two or three it is, from
the row already selected or another. Found on the Mac (F14): the pill of a
pair's right page selected its row with the focus on the left page, so the
bar showed the left page's address. A page that isn't in the row named
(the pane drew a row that has since changed), and an unknown row or page,
change nothing and say so. This fails if a pill's click focuses the row's
first page, leaves the selection where it was, or acts on a page that
isn't in the row named.

```rust
#[test]
fn a_pills_click_makes_its_page_the_active_viewer() {
    let mut n = three();
    for (page, row, at) in [("a3", "t1", 2), ("a2", "t1", 1), ("a1", "t1", 0), ("c2", "t3", 1), ("b1", "t2", 0), ("a3", "t1", 2)] {
        assert!(n.select_page(row, page), "{page}");
        assert_eq!(n.selected(), Some(row), "{page}");
        assert_eq!((focus(&n), focused(&n).as_deref()), (at, Some(page)), "{page}");
    }
    let mut n = sample();
    assert!(n.select_page("r2", "e2"));
    assert_eq!((n.selected(), focus(&n), focused(&n).as_deref()), (Some("r2"), 1, Some("e2")), "a pair's right page (F14)");
    let before = snap(&n);
    for (row, page) in [("r3", "e2"), ("r2", "nope"), ("nope", "e2"), ("nope", "nope")] {
        assert!(!n.select_page(row, page), "{row} {page}");
        assert_eq!(snap(&n), before, "{row} {page} changes nothing");
    }
}
```

### A press and its release (S3)

The pane's press and the select of its release name the same row and
page (`choose`): the press changes the selection, and the release finds
it so already (`Same`), so main applies it once (`main.md`, "Messages
from the pane"). A row named without a page focuses its first page; an
unknown row, or a page not in the row named, is `Unknown` and changes
nothing. This fails if `choose` calls a selection that changes nothing
a change (main would save and redraw twice for one click), or one that
changes the row or the focused page the same.

```rust
#[test]
fn choose_says_whether_the_selection_changed() {
    let mut n = three();
    assert!(n.select("t1"));
    assert_eq!(n.choose("t1", Some("a2")), Chosen::Changed, "the focus moves in the row");
    assert_eq!(n.choose("t1", Some("a2")), Chosen::Same, "the release after it");
    assert_eq!((focus(&n), focused(&n).as_deref()), (1, Some("a2")));
    assert_eq!(n.choose("t3", Some("c2")), Chosen::Changed, "another row");
    assert_eq!(n.choose("t3", Some("c2")), Chosen::Same);
    assert_eq!(n.choose("t3", None), Chosen::Changed, "the row alone: its first page");
    assert_eq!((n.selected(), focus(&n)), (Some("t3"), 0));
    assert_eq!(n.choose("t3", None), Chosen::Same);
    let before = snap(&n);
    for (row, page) in [("nope", None), ("t1", Some("c2")), ("t3", Some("nope")), ("nope", Some("a1"))] {
        assert_eq!(n.choose(row, page), Chosen::Unknown, "{row} {page:?}");
        assert_eq!(snap(&n), before, "{row} {page:?} changes nothing");
    }
}
```

### New

New makes a launcher (D118, D217) in a new single row at the start of the
list, index 0 of the items, a loose row, so before the section's rows; it selects that row and focuses its page, and leaves the other
rows alone. The launcher is a page of the launcher's kind, with no address
and no title (`is_launcher`). It works on an empty navigator too. This
fails if New makes a terminal or a web page, puts the row elsewhere, in a
section, or leaves the old selection or focus.

```rust
#[test]
fn new_makes_a_selected_launcher_row_at_the_start_of_the_list() {
    let mut n = sample();
    assert!(n.select("r2"));
    n.click(1);
    let id = n.new_launcher();
    assert_eq!(n.rows().len(), 5);
    assert_eq!(&n.items()[1..], &sample_items());
    let last = n.rows()[0];
    assert_eq!(n.items().iter().position(|i| matches!(i, Item::Section(_))), Some(3), "before the first section");
    assert_eq!(last.pages[0].id, id);
    assert_eq!(last.pages[0], Page { id: id.clone(), title: String::new(), url: String::new(), kind: Kind::Launcher, zoom: None });
    assert!(last.pages[0].is_launcher());
    assert_eq!(section_of(&n, &last.id), None);
    assert!(last.pages.len() == 1);
    assert_eq!(n.selected(), Some(last.id.as_str()));
    assert_eq!(focus(&n), 0);
    assert_eq!(focused(&n), Some(id));

    let mut empty = Navigator::new();
    let id = empty.new_launcher();
    assert_eq!(empty.rows().len(), 1);
    assert_eq!(focused(&empty), Some(id));
}
```

Open Terminal adds a row as New does, but holding a terminal: first in
the list, before any section, selected and focused, with a new page id
and no address or title; the other rows stay. This fails if it turns the
selected launcher or page into the terminal, or places the row elsewhere.

```rust
#[test]
fn open_terminal_makes_a_selected_terminal_row_at_the_start_of_the_list() {
    let mut n = sample();
    let launcher = n.new_launcher();
    let id = n.new_terminal();
    assert_ne!(id, launcher);
    assert_eq!(n.rows().len(), 6);
    assert_eq!(&n.items()[2..], &sample_items());
    let first = n.rows()[0];
    assert_eq!(first.pages, vec![Page { id: id.clone(), title: String::new(), url: String::new(), kind: Kind::Terminal, zoom: None }]);
    assert_eq!(section_of(&n, &first.id), None);
    assert!(n.rows()[1].pages[0].is_launcher(), "the launcher stays");
    assert_eq!(n.selected(), Some(first.id.as_str()));
    assert_eq!(focused(&n), Some(id));
}
```

Only a page of the launcher's kind is the launcher (UB-P1): a web page is
not, with an address or with none (a page another page opened with no
address), and a terminal is not. This fails if `is_launcher` is told by
the address, or takes a terminal for the launcher.

```rust
#[test]
fn only_the_launchers_kind_is_the_launcher() {
    let launcher = Page { id: "e1".into(), title: String::new(), url: String::new(), kind: Kind::Launcher, zoom: None };
    assert!(launcher.is_launcher());
    assert!(!Page { kind: Kind::Page, ..launcher.clone() }.is_launcher(), "a web page with no address");
    assert!(!Page { kind: Kind::Page, url: "https://a.example/".into(), ..launcher.clone() }.is_launcher());
    assert!(!Page { kind: Kind::Terminal, ..launcher }.is_launcher());
}
```

A page typed on the launcher whose first load fails goes back to being
the launcher when the user leaves its error page with Back (O7 round 1,
D174: Back returns to what was there before). `back_to_launcher` makes the
web page `id` a launcher again, in its place, with its id, no address and
no title; it is refused for anything that isn't a web page (a launcher, a
terminal, an unknown id), which it leaves as it was. This fails if it
makes a new row or id, changes another page, or turns a terminal or a
launcher into anything.

```rust
#[test]
fn a_page_goes_back_to_the_launcher_in_its_place() {
    let mut n = sample();
    let id = n.new_launcher();
    let row = n.selected().unwrap().to_string();
    assert_eq!(n.typed("https://example.com/"), id, "typed on the launcher, the launcher's page");
    let before = n.items().to_vec();
    let written = n.to_toml();
    assert!(n.back_to_launcher(&id));
    assert_ne!(n.to_toml(), written, "the change is written, so main saves it");
    assert_eq!(n.items().len(), before.len());
    assert_eq!(&n.items()[1..], &before[1..]);
    assert_eq!(n.rows()[0].id, row);
    assert_eq!(n.rows()[0].pages[0], Page { id: id.clone(), title: String::new(), url: String::new(), kind: Kind::Launcher, zoom: None });
    assert_eq!(focused(&n), Some(id.clone()));
    let after = n.items().to_vec();
    assert!(!n.back_to_launcher(&id), "already a launcher");
    assert_eq!(n.items(), after.as_slice());
    let terminal = n.new_terminal();
    let after_terminal = n.items().to_vec();
    for other in [terminal.as_str(), "nope"] {
        assert!(!n.back_to_launcher(other), "{other}");
        assert_eq!(n.items(), after_terminal.as_slice(), "{other}");
    }
}
```

### Home

Home (D169) makes the page `id` home in its place: while home is the launcher (`home_address`,
the setting empty), the page becomes the launcher, as New's is, keeping its id
and its row's place, with no address and no title. A web page, a
terminal, and one page of a row of two or three each become the
launcher there, and the row's other pages are left as they were; the
selection and the focus stay where they were, also when the page is in
a row not selected. The change is written, so main saves it. The
launcher is home already, and an unknown id has no page: each is refused
and changes nothing. This fails if Home makes a new row or id, changes
another page (the other half of a pair, say), keeps the page's address,
moves the selection or the focus, or turns a launcher into anything.

```rust
#[test]
fn home_changes_only_that_page_in_each_place_of_a_row() {
    let launcher = |id: &str| Page { id: id.to_string(), title: String::new(), url: String::new(), kind: Kind::Launcher, zoom: None };
    for (row, id) in [("r4", "p2"), ("r1", "p1"), ("r2", "e2"), ("r2", "e1")] {
        let mut n = sample();
        assert!(n.select_page(row, id), "{id}");
        let before = n.items().to_vec();
        let written = n.to_toml();
        assert!(n.home(id), "{id}");
        assert_ne!(n.to_toml(), written, "{id}: the change is written, so main saves it");
        let mut want = before.clone();
        let r = row_in(&mut want, row);
        let at = r.pages.iter().position(|p| p.id == id).unwrap();
        r.pages[at] = launcher(id);
        assert_eq!(n.items(), want.as_slice(), "{id}: only the page itself changes");
        assert_eq!(n.selected(), Some(row), "{id}");
        assert_eq!(focused(&n), Some(id.to_string()), "{id}");
        let after = n.items().to_vec();
        assert!(!n.home(id), "{id}: the launcher is home already");
        assert_eq!(n.items(), after.as_slice(), "{id}");
    }
    let mut n = three();
    assert!(n.select_page("t1", "a2"));
    assert!(n.home("a2"), "the middle third of a full row");
    let pages: Vec<_> = n.rows()[0].pages.iter().map(|p| (p.id.as_str(), p.kind)).collect();
    assert_eq!(pages, [("a1", Kind::Page), ("a2", Kind::Launcher), ("a3", Kind::Page)]);
    let before = n.items().to_vec();
    assert!(!n.home("nope"));
    assert_eq!(n.items(), before.as_slice());
    let mut n = sample();
    let id = n.new_launcher();
    let before = n.items().to_vec();
    assert!(!n.home(&id), "New's launcher is home already");
    assert_eq!(n.items(), before.as_slice());
    let mut n = sample();
    assert!(n.select_page("r2", "e2"));
    assert!(n.home("p1"), "a terminal in a row not selected");
    let p = &get(&n, "r1").pages[0];
    assert_eq!((p.id.as_str(), p.kind, p.url.as_str()), ("p1", Kind::Launcher, ""));
    assert_eq!((n.selected(), focused(&n).as_deref()), (Some("r2"), Some("e2")), "the selection and focus stay");
}
```

What home is (`home_address`) and Home with an address as home are
tested with the settings (`home_follows_the_setting`, under "The
settings"; `the_bar_and_the_menu_agree_on_home`, above).

### What is dropped on the launcher

A page may hand the launcher a web address, but not a `file:`, `data:` or
`blob:` one, in any case of the scheme as typed, once normalized (D147).
This fails if any of the three is let through, or a web address is
refused.

```rust
#[test]
fn a_page_may_not_hand_the_launcher_a_file_or_data_address() {
    for input in [
        "file:///etc/hostname",
        "FILE:///etc/hostname",
        "data:text/html,hi",
        "Data:text/plain,x",
        "blob:http://localhost:8080/0b0c",
        "BLOB:https://a.example/1",
    ] {
        let url = normalize_input(input).unwrap_or_else(|| panic!("{input} normalizes"));
        assert!(!page_may_hand(&url), "{input}");
    }
    for input in ["https://a.example/", "localhost:8080/red", "a.example/file:x"] {
        let url = normalize_input(input).unwrap();
        assert!(page_may_hand(&url), "{input}");
    }
    assert!(!page_may_hand("mako-new:1"), "a new document's address, as the engine gives a link's");
    assert!(!page_may_hand("mako-source:1"), "a page's source's address");
}
```

A link the user opens behind opens what a click would in place (the
Human, 2026-12-05 06:47): a local page's link to a local file (its HTML
page, say) makes a waiting lane, though no page may hand one by a drag
(D147, above); a web page's never does, nor a `data:`, `blob:` or
`javascript:` address from any page. A web address opens behind from
either.

```rust
#[test]
fn a_link_opened_behind_opens_what_a_click_would() {
    let local = "file:///home/u/site/index.html";
    let web = "https://a.example/";
    assert!(opens_behind_from(local, "file:///home/u/site/about.html"));
    assert!(!page_may_hand("file:///home/u/site/about.html"), "D147 still refuses the drag");
    assert!(!opens_behind_from(web, "file:///home/u/site/about.html"));
    for url in ["data:text/html,hi", "blob:https://a.example/1", "javascript:alert(1)"] {
        assert!(!opens_behind_from(local, url) && !opens_behind_from(web, url), "{url}");
    }
    assert!(opens_behind_from(local, "https://b.example/") && opens_behind_from(web, "https://b.example/"));
    for hidden in [
        "file:///home/u/site/..%2F..%2Fx%2Fevil.html",
        "file:///home/u/site/..%2f..%2fx%2fevil.html",
        "file:///home/u/site/..%5C..%5Cx%5Cevil.html",
        "file:///home/u/site/a%5cb.html",
    ] {
        assert!(!opens_behind_from(local, hidden), "an encoded slash: {hidden}");
    }
    assert!(opens_behind_from(local, "file:///home/u/site/a%20b.html"), "another encoding is no slash");
    assert!(opens_behind_from(local, "file:///home/u/site/a.html?q=%2F"), "nor one in the query");
}
```

What is dropped on the launcher opens there (D143): the first URL in the
launcher's own page, which keeps its id and its row's place, and each of
the others in a new single row of its own, right after the launcher's row,
in the order given and in the same section, with ids no other row or page
has, page first. The selection and the focus stay on the launcher's row,
which now shows the first URL. The launcher here sits in a section, in
the middle of its rows, so "after its row" and "in its section" can't
pass by appending at the end of the list or of the section. This fails if the first URL goes
anywhere but the launcher, the others are put elsewhere or out of order,
or the selection moves.

```rust
#[test]
fn what_is_dropped_on_the_launcher_opens_there_and_in_rows_after_it() {
    let mut items = sample_items();
    let launcher = Page { id: "p5".into(), title: String::new(), url: String::new(), kind: Kind::Launcher, zoom: None };
    let Item::Section(local) = &mut items[2] else { panic!("the sample's section") };
    local.rows.insert(1, row("r5", launcher, None));
    let mut n = Navigator::from_items(items);
    assert!(n.select("r5"));
    let urls: Vec<String> = ["file:///a.html", "file:///b.html", "https://c.example/"].map(String::from).into();
    assert!(n.dropped("p5", &urls));
    assert_eq!(row_ids(&n), ["r1", "r4", "r2", "r5", "e5", "e7", "r3"]);
    let page = |id: &str, url: &str| Page { id: id.into(), title: String::new(), url: url.into(), kind: Kind::Page, zoom: None };
    assert_eq!(get(&n, "r5"), &row("r5", page("p5", "file:///a.html"), None));
    assert_eq!(get(&n, "e5"), &row("e5", page("e4", "file:///b.html"), None));
    assert_eq!(get(&n, "e7"), &row("e7", page("e6", "https://c.example/"), None));
    for r in ["r5", "e5", "e7", "r3"] {
        assert_eq!(section_of(&n, r).as_deref(), Some("s1"), "{r} in the launcher's section");
    }
    assert_eq!(n.selected(), Some("r5"));
    assert_eq!(focused(&n).as_deref(), Some("p5"));
}
```

Only the launcher takes a drop, and only with something to open: a drop
on a terminal, on a web page that has an address (either side of a pair),
on an unknown id, on the launcher once it has opened what was dropped, or
of no URL at all, is refused and leaves the rows as they were. This fails
if `dropped` changes any page but the launcher, or turns the launcher into
an empty-address page that is still a launcher.

```rust
#[test]
fn only_the_launcher_takes_a_drop() {
    let mut n = sample();
    let id = n.new_launcher();
    let before = n.items().to_vec();
    let one = vec!["file:///a.html".to_string()];
    assert!(!n.dropped(&id, &[]), "nothing to open");
    assert_eq!(n.items(), before.as_slice());
    for other in ["p1", "e1", "e2", "p2", "nope"] {
        assert!(!n.dropped(other, &one), "{other}");
        assert_eq!(n.items(), before.as_slice(), "{other}");
    }
    assert!(n.dropped(&id, &one));
    let after = n.items().to_vec();
    assert!(!n.dropped(&id, &one), "no longer the launcher");
    assert_eq!(n.items(), after.as_slice());
}
```

A page another page opened with no address (`window.open()`; WebKitGTK
hands its row an empty URL) is a web page from the start, not the
launcher: it can't be made a terminal and takes no drop, and its row is
left as it was. This fails if the launcher is told by a page having no
address rather than by its kind (UB-P1). Its row is saved before its
first commit (main saves when the row is made), as a web page with no
address, in version 3, and it reads back as that web page, not as the
launcher: only a version-1 or version-2 file holds a launcher that way
(`old_launchers`). This fails too if the old files' rule is applied to the
file the browser writes now.

```rust
#[test]
fn a_page_opened_with_no_address_is_not_the_launcher() {
    let mut n = Navigator::new();
    let opener = n.typed("https://a.example/");
    let id = n.ids().take();
    assert!(n.open_after(&opener, id.clone(), ""));
    let born = n.page(&id).unwrap().clone();
    assert_eq!((born.kind, born.url.as_str()), (Kind::Page, ""));
    assert!(!born.is_launcher());
    let before = n.items().to_vec();
    assert!(!n.dropped(&id, &["file:///a.html".to_string()]));
    assert_eq!(n.items(), before.as_slice());
    let text = n.to_toml();
    assert!(text.starts_with("version = 7\n") && text.contains("url = \"\"\nkind = \"page\""), "written as a web page\n{text}");
    let again = reload(&n);
    assert_eq!(again.page(&id), Some(&born), "read back as the web page it was");
    assert_eq!(again.to_toml(), text);
}
```

### A typed URL

With a row selected, a typed URL navigates the focused page, even a
terminal (D42): it keeps its id, becomes a web page with that URL, and its
title becomes empty until the engine reports one. Nothing else changes,
neither the other rows nor the selection nor the focus. In a pair, the
focused half is the one navigated. This fails if `typed` navigates the wrong
half, makes a new row, keeps a terminal's kind or its old title, or touches
another row.

```rust
#[test]
fn a_typed_url_navigates_the_focused_page_even_a_terminal() {
    let mut n = sample();
    assert!(n.select("r1"));
    let mut want = sample_items();
    assert_eq!(n.typed("https://a.example/"), "p1");
    let r1 = n.rows()[0];
    assert_eq!(r1.pages[0].kind, Kind::Page);
    assert_eq!(r1.pages[0].url, "https://a.example/");
    assert_eq!(r1.pages[0].title, "");
    let p1 = &mut row_in(&mut want, "r1").pages[0];
    p1.kind = Kind::Page;
    p1.url = "https://a.example/".to_string();
    p1.title = String::new();
    assert_eq!(n.items(), want.as_slice());
    assert_eq!(n.selected(), Some("r1"));
    assert_eq!(focused(&n).as_deref(), Some("p1"));

    // In a pair, the focused half is the one navigated.
    assert!(n.select("r2"));
    n.click(1);
    assert_eq!(n.typed("https://b.example/"), "e2");
    let r2 = get(&n, "r2");
    assert_eq!(r2.pages[0], page("e1", Kind::Page));
    let mut e2 = page("e2", Kind::Page);
    e2.url = "https://b.example/".to_string();
    e2.title = String::new();
    assert_eq!(r2.pages.get(1), Some(&e2));
    assert_eq!(section_of(&n, "r2").as_deref(), Some("s1"));
    assert_eq!(n.rows().len(), 4);
    assert_eq!(focus(&n), 1);
    assert_eq!(focused(&n).as_deref(), Some("e2"));

    // In a row of three, the focused page, at any place, is the one navigated.
    for (at, id) in [(2, "a3"), (1, "a2")] {
        let mut n = three();
        assert!(n.select("t1"));
        n.click(at);
        assert_eq!(n.typed("https://c.example/"), id);
        let t1 = get(&n, "t1");
        assert_eq!(page_ids(t1), ["a1", "a2", "a3"]);
        assert_eq!(t1.pages[at].url, "https://c.example/");
        assert!(t1.pages.iter().filter(|p| p.id != id).all(|p| p.url != "https://c.example/"));
    }
}
```

With nothing selected, a typed URL makes a new page row at the start of
the list (D217), index 0 of the items, a loose row, selected and focused, and leaves the other rows
alone. This fails if `typed` with nothing selected changes an existing row
or doesn't select the new one.

```rust
#[test]
fn a_typed_url_with_nothing_selected_makes_a_new_row() {
    let mut n = sample();
    let id = n.typed("https://c.example/");
    assert_eq!(n.rows().len(), 5);
    assert_eq!(&n.items()[1..], &sample_items());
    let last = n.rows()[0];
    assert_eq!(last.pages[0].id, id);
    assert_eq!(last.pages[0].kind, Kind::Page);
    assert_eq!(last.pages[0].url, "https://c.example/");
    assert_eq!(section_of(&n, &last.id), None);
    assert!(last.pages.len() == 1);
    assert_eq!(n.selected(), Some(last.id.as_str()));
    assert_eq!(focused(&n), Some(id));

    let mut empty = Navigator::new();
    empty.typed("https://d.example/");
    assert_eq!(empty.rows().len(), 1);
}
```

### New loose rows

A new loose row, from New or from a typed URL with nothing selected, goes
first in the list, before any section and before the loose rows already
there (D217). A second one goes first too, so the newest is first. With
only a section it is still first, before that section. It is
selected and focused as before. This fails if `push` appends the row
after the sections, or after the last loose row, as it did before D217.

```rust
#[test]
fn a_new_loose_row_goes_after_the_last_loose_row() {
    let items = || {
        vec![
            loose(row("r1", page("p1", Kind::Page), None)),
            section("s1", "Local", vec![row("r2", page("e1", Kind::Page), None), row("r3", page("e3", Kind::Page), None)]),
        ]
    };
    let mut n = Navigator::from_items(items());
    let id = n.new_launcher();
    let made = n.selected().unwrap().to_string();
    assert_eq!(row_ids(&n), [made.as_str(), "r1", "r2", "r3"], "New");
    assert_eq!(section_of(&n, &made), None, "New makes a loose row");
    assert_eq!(focused(&n), Some(id));
    let made2 = {
        n.new_launcher();
        n.selected().unwrap().to_string()
    };
    assert_eq!(row_ids(&n), [made2.as_str(), made.as_str(), "r1", "r2", "r3"], "a second New");

    let mut n = Navigator::from_items(items());
    let id = n.typed("https://c.example/");
    let made = n.selected().unwrap().to_string();
    assert_eq!(row_ids(&n), [made.as_str(), "r1", "r2", "r3"], "a typed URL");
    assert_eq!(focused(&n), Some(id));

    let mut n = Navigator::from_items(items().split_off(1));
    n.new_launcher();
    let made = n.selected().unwrap().to_string();
    assert_eq!(row_ids(&n), [made.as_str(), "r2", "r3"], "New with only a section's rows");
    assert_eq!(section_of(&n, &made), None);
}
```

### Moving a row by its index

`move_row`'s `to` is the row's index among all the rows after the move, as
the pane counts them, clamped to the last place. So moving the first of
four rows to 1 swaps it with the second, where "insert before the row now
at 1" would leave the list as it was. A row moved by its index stays where
it is, in its section or loose: the large `to` puts `r1`, a loose row,
after the section, last. The selection and focus follow the row, and an
unknown row is refused. This fails if `to` is read as "insert before", if
a large `to` panics instead of clamping, or if the move changes a row or
loses the selection.

```rust
#[test]
fn moving_a_row_reorders_and_clamps() {
    let mut n = sample();
    assert!(n.move_row("r1", 1));
    assert_eq!(row_ids(&n), ["r4", "r1", "r2", "r3"]);
    assert!(n.move_row("r3", 2));
    assert_eq!(row_ids(&n), ["r4", "r1", "r3", "r2"]);

    let mut n = sample();
    assert!(n.select("r2"));
    n.click(1);
    assert!(n.move_row("r4", 0));
    assert_eq!(row_ids(&n), ["r4", "r1", "r2", "r3"]);
    assert!(n.move_row("r2", 3));
    assert_eq!(row_ids(&n), ["r4", "r1", "r3", "r2"]);
    assert!(n.move_row("r1", 99));
    assert_eq!(row_ids(&n), ["r4", "r3", "r2", "r1"]);
    assert_eq!(section_of(&n, "r1"), None, "a loose row moved past a section stays loose");
    assert_eq!(n.selected(), Some("r2"));
    assert_eq!(focused(&n).as_deref(), Some("e2"));
    // The rows themselves are untouched.
    let sorted = |n: &Navigator| {
        let mut rows: Vec<Row> = n.rows().into_iter().cloned().collect();
        rows.sort_by(|a, b| a.id.cmp(&b.id));
        rows
    };
    assert_eq!(sorted(&n), sorted(&sample()));

    let before = snap(&n);
    assert!(!n.move_row("r9", 0));
    assert_eq!(snap(&n), before);
}
```

A move by index past its section's rows keeps the row in its section, at
the section's first or last place, and a loose row's index among a
section's rows puts it after the section: the move never takes a row into
a section or out of one, which `move_row_to` does. So the pane's drag,
which offers a row only places among its own section's rows (`target`, in
`pane.html`), can't put the list in another order than it draws. Before
sections this was G15's open question, and the test was ignored; it is
now the rule. This fails if a move by index changes a row's section.

```rust
#[test]
fn a_move_by_index_keeps_the_row_in_its_section() {
    let mut n = sample();
    assert!(n.move_row("r3", 0));
    assert_eq!(row_ids(&n), ["r1", "r4", "r3", "r2"], "a section's row to the very top: its section's first");
    assert_eq!(section_of(&n, "r3").as_deref(), Some("s1"));
    assert!(n.move_row("r1", 3));
    assert_eq!(row_ids(&n), ["r4", "r3", "r2", "r1"], "a loose row among the section's rows: after it");
    assert_eq!(section_of(&n, "r1"), None);
    let mut n = sample();
    assert!(n.move_out("e2", 0));
    let new = n.rows()[2].id.clone();
    assert_eq!(row_ids(&n), ["r1", "r4", new.as_str(), "r2", "r3"], "a page out of a section's row, to the top: the section's first");
    assert_eq!(section_of(&n, &new).as_deref(), Some("s1"));
}
```

### Sections

A section is made empty, open, with its name bounded as a title is, at
the place of the list given (clamped), with a new id from the same counter
as rows and pages; sections may share a name. It is renamed, bounded the
same way, and collapsed and opened, each saying whether anything changed:
the same name or state again, and an unknown id, is no change. A section
can be empty. This fails if a section's id repeats another's, its name is
kept unbounded, or a repeat or an unknown id reports a change.

```rust
#[test]
fn sections_are_made_named_and_collapsed() {
    let mut n = sample();
    let ids_before = all_ids(&n);
    let work = n.new_section(1, "  Work  ");
    assert!(!ids_before.contains(&work), "{work} is new");
    assert!(matches!(&n.items()[1], Item::Section(s) if s.id == work && s.name == "Work" && !s.collapsed && s.rows.is_empty()));
    assert_eq!(row_ids(&n), ["r1", "r4", "r2", "r3"], "an empty section holds no row");
    let again = n.new_section(99, "Work");
    assert_ne!(again, work, "two sections may share a name");
    assert_eq!(n.items().last().map(Item::id), Some(again.as_str()), "a place past the end is the last");
    let long = "x".repeat(MAX_TITLE_CHARS + 50);
    assert!(n.rename_section(&work, &long));
    assert!(matches!(&n.items()[1], Item::Section(s) if s.name.chars().count() == MAX_TITLE_CHARS));
    assert!(!n.rename_section(&work, &long), "the same name again is no change");
    assert!(n.rename_section(&work, "Home"));
    assert!(n.set_collapsed(&work, true));
    assert!(!n.set_collapsed(&work, true), "collapsed already");
    assert!(matches!(&n.items()[1], Item::Section(s) if s.collapsed && s.name == "Home"));
    assert!(n.set_collapsed(&work, false));
    let before = snap(&n);
    for unknown in ["x9", "r1", "e1"] {
        assert!(!n.rename_section(unknown, "Y") && !n.set_collapsed(unknown, true), "{unknown}");
        assert!(!n.delete_section(unknown) && !n.move_section(unknown, 0), "{unknown}");
    }
    assert_eq!(snap(&n), before, "an id that isn't a section's changes nothing");
}
```

Deleting a section keeps its rows: they become loose rows in its place, in
its order, and the selection, the focus and each row's split stay. An
empty section deleted leaves nothing behind. This fails if deleting a
section closes its rows, moves them elsewhere or reorders them, or moves
the selection.

```rust
#[test]
fn deleting_a_section_keeps_its_rows_in_its_place() {
    let mut n = sample();
    assert!(n.select("r2"));
    n.click(1);
    assert!(n.set_split(vec![0.3]));
    let tail = n.new_section(99, "Tail");
    assert!(n.delete_section("s1"));
    assert_eq!(row_ids(&n), ["r1", "r4", "r2", "r3"]);
    assert!(n.items()[..4].iter().all(|i| matches!(i, Item::Row(_))), "{:?}", n.items());
    assert_eq!((n.selected(), focused(&n).as_deref()), (Some("r2"), Some("e2")));
    assert_eq!(n.split(), [0.3]);
    assert!(n.delete_section(&tail));
    assert_eq!(n.items().len(), 4);
}
```

A section moves with its rows to the place of the list given, counted
after the move and clamped. A row moves into a section, at a place among
its rows (clamped), and out of one to a place of the list, by
`move_row_to`; a page leaves its row into a new row in a section, or
loose, by `move_out_to`, and a lone page's row moves instead, keeping its
id. An unknown section is refused, changing nothing. The selection and the
focus follow the rows. This fails if a row lands elsewhere, a section's
rows are left behind, or a refused move changes something.

```rust
#[test]
fn rows_and_pages_move_into_and_out_of_sections() {
    let mut n = sample();
    assert!(n.select("r4"));
    assert!(n.move_section("s1", 0));
    assert_eq!(row_ids(&n), ["r2", "r3", "r1", "r4"]);
    assert_eq!(n.items()[0].id(), "s1");
    assert!(n.move_row_to("r4", Some("s1"), 1));
    assert_eq!(row_ids(&n), ["r2", "r4", "r3", "r1"]);
    assert_eq!(section_of(&n, "r4").as_deref(), Some("s1"));
    assert!(n.move_row_to("r2", None, 99));
    assert_eq!(row_ids(&n), ["r4", "r3", "r1", "r2"]);
    assert_eq!(section_of(&n, "r2"), None);
    assert!(n.move_row_to("r1", Some("s1"), 99), "past the end: the section's last");
    assert_eq!(row_ids(&n), ["r4", "r3", "r1", "r2"]);
    assert_eq!(section_of(&n, "r1").as_deref(), Some("s1"));
    assert_eq!((n.selected(), focused(&n).as_deref()), (Some("r4"), Some("p2")));

    let empty = n.new_section(99, "Empty");
    assert!(n.move_out_to("e2", Some(&empty), 0));
    let new = section_rows(&n, &empty);
    assert_eq!(new.len(), 1);
    assert_eq!(page_ids(get(&n, &new[0])), ["e2"]);
    assert_eq!(page_ids(get(&n, "r2")), ["e1"]);
    assert!(n.move_out_to("e1", Some(&empty), 0), "a lone page's row moves, keeping its id");
    assert_eq!(section_rows(&n, &empty), ["r2".to_string(), new[0].clone()]);
    assert!(n.move_out_to("e1", None, 0));
    assert_eq!(n.items()[0].id(), "r2");

    let before = snap(&n);
    assert!(!n.move_row_to("r3", Some("x9"), 0) && !n.move_out_to("e3", Some("x9"), 0), "unknown section");
    assert!(!n.move_row_to("r3", Some("r4"), 0), "a row's id isn't a section's");
    assert!(!n.move_row_to("x9", None, 0) && !n.move_out_to("x9", None, 0), "unknown row or page");
    assert_eq!(snap(&n), before);
}
```

`section_rows` is the ids of a section's rows, in order.

```rust
fn section_rows(n: &Navigator, id: &str) -> Vec<String> {
    n.items().iter().find(|i| i.id() == id).map(|i| i.rows().iter().map(|r| r.id.clone()).collect()).unwrap_or_default()
}
```

Next row and Previous row walk the rows the pane draws, in the list's
order: those in open sections included, a collapsed section's passed
over but for the selected row, drawn under its header, from which they
leave the section at once, either way. A close of the selected row picks
its neighbour the same way, the next row drawn, never a hidden row of its
section. With every row in collapsed sections and nothing selected, there
is nowhere to go; a close of the last row drawn then selects nothing, the
empty view (D54: no row the pane draws), rather than a hidden row, in its
own collapsed section or another. This fails if a collapsed section's
hidden rows are stepped into, from outside it or from its selected row,
or a close selects one.

```rust
#[test]
fn next_row_walks_only_the_rows_the_pane_draws() {
    let mut n = sample();
    let walk = |n: &mut Navigator, forward: bool, steps: usize| {
        (0..steps).map(|_| {
            n.select_next(forward);
            n.selected().unwrap().to_string()
        }).collect::<Vec<_>>()
    };
    assert_eq!(walk(&mut n, true, 5), ["r1", "r4", "r2", "r3", "r1"], "an open section's rows are walked");
    assert!(n.set_collapsed("s1", true));
    assert_eq!(walk(&mut n, true, 3), ["r4", "r1", "r4"], "a collapsed section's rows are passed over");
    assert_eq!(walk(&mut n, false, 2), ["r1", "r4"]);
    assert!(n.select("r2"));
    assert_eq!(walk(&mut n, true, 4), ["r1", "r4", "r1", "r4"], "from a collapsed section's selected row, Next leaves it at once: r3 stays hidden");
    assert!(n.select("r3"));
    assert_eq!(walk(&mut n, false, 4), ["r4", "r1", "r4", "r1"], "Previous row the same: r2 stays hidden");

    assert!(n.select("r1"));
    assert!(n.close("p1"));
    assert_eq!(n.selected(), Some("r4"), "a close passes over the collapsed section");
    assert!(n.select("r2"));
    assert!(n.close("e1") && n.close("e2"));
    assert_eq!(n.selected(), Some("r4"), "a close under the collapsed header goes to the next row drawn, not its hidden r3");

    let mut n = Navigator::from_items(vec![section("s1", "A", vec![row("r1", page("p1", Kind::Page), None)])]);
    assert!(n.set_collapsed("s1", true));
    assert!(!n.select_next(true), "only collapsed rows, nothing selected: nowhere to go");
    let mut n = Navigator::from_items(vec![
        loose(row("r1", page("p1", Kind::Page), None)),
        section("s1", "A", vec![row("r2", page("p2", Kind::Page), None)]),
    ]);
    assert!(n.set_collapsed("s1", true) && n.select("r1") && n.close("p1"));
    assert_eq!(n.selected(), None, "only a collapsed row left: nothing is selected");
    let mut n = Navigator::from_items(vec![
        section("s1", "A", vec![row("r1", page("p1", Kind::Page), None)]),
        section("s2", "B", vec![row("r2", page("p2", Kind::Page), None)]),
    ]);
    assert!(n.set_collapsed("s1", true) && n.set_collapsed("s2", true) && n.select("r1") && n.close("p1"));
    assert_eq!(n.selected(), None, "the last row of a collapsed section closed: none from another collapsed one");
    let mut n = Navigator::from_items(vec![section(
        "s1",
        "A",
        vec![row("r1", page("p1", Kind::Page), None), row("r2", page("p2", Kind::Page), None)],
    )]);
    assert!(n.set_collapsed("s1", true) && n.select("r1") && n.close("p1"));
    assert_eq!(n.selected(), None, "the shown row closed, only its hidden sibling left: the empty view, nothing drawn");
}
```

Rows in sections take part in every other operation as loose rows do: a
page from a loose row joins a row in a section, and one from a section's
row joins a loose row, at the place given, the selection following as it
does between loose rows: a page joins any row with room, in whichever
section (G15's rule of joining only within one's own group no longer
holds). A new page from a page, a link opened
behind, and Reopen closed row put their rows beside the opener's row, or
back where the closed one was, in its section. This fails if a page can't
join a row across sections, or a new row lands outside its section.

```rust
#[test]
fn rows_in_sections_take_part_like_loose_rows() {
    let mut n = three();
    assert!(n.select("t2"));
    assert!(n.move_page("b1", "t4", 0), "a loose row's page into a section's row");
    assert_eq!(page_ids(get(&n, "t4")), ["b1", "d1"]);
    assert_eq!((n.selected(), focused(&n).as_deref()), (Some("t4"), Some("b1")));
    assert!(n.move_page("d1", "t3", 1), "a section's row's page into a loose row");
    assert_eq!(page_ids(get(&n, "t3")), ["c1", "d1", "c2"]);

    let mut n = sample();
    assert!(n.select("r3"));
    let opened = n.ids().take();
    assert!(n.open_after("e3", opened.clone(), "https://n.example/"));
    let new = n.selected().unwrap().to_string();
    assert_eq!(section_rows(&n, "s1"), ["r2".to_string(), "r3".to_string(), new.clone()]);
    let behind = n.open_behind("e1", "https://b.example/", "").unwrap();
    let behind_row = n.rows().iter().find(|r| r.pages[0].id == behind).unwrap().id.clone();
    assert_eq!(section_rows(&n, "s1"), ["r2".to_string(), behind_row, "r3".to_string(), new]);
    assert!(n.close("e3"));
    assert!(n.reopen().is_some());
    let back = n.selected().unwrap().to_string();
    assert_eq!(section_of(&n, &back).as_deref(), Some("s1"), "reopened in its section");
}
```

### Joining a row (D179)

`move_page(page, row, at)` with another row than the page's own: the page
joins `row` at place `at`, counted in the row as it ends up, and leaves its
old row, which disappears if it is left empty. Here every place of a
single row (0 and 1) and of a pair (0, 1 and 2) is tried, from a single
row (whose row goes) and from a pair (which keeps its other page). The
pages are moved whole. This fails if the place is ignored, counted from the
other end, or off by one, if the emptied row is left behind, or if the
page left behind in a pair moves.

```rust
#[test]
fn joining_puts_the_page_at_the_place_given() {
    let cases: [(&str, &str, usize, Shape); 5] = [
        ("b1", "t3", 0, &[("t1", &["a1", "a2", "a3"]), ("t3", &["b1", "c1", "c2"]), ("t4", &["d1"])]),
        ("b1", "t3", 1, &[("t1", &["a1", "a2", "a3"]), ("t3", &["c1", "b1", "c2"]), ("t4", &["d1"])]),
        ("b1", "t3", 2, &[("t1", &["a1", "a2", "a3"]), ("t3", &["c1", "c2", "b1"]), ("t4", &["d1"])]),
        ("c1", "t2", 0, &[("t1", &["a1", "a2", "a3"]), ("t2", &["c1", "b1"]), ("t3", &["c2"]), ("t4", &["d1"])]),
        ("c2", "t2", 1, &[("t1", &["a1", "a2", "a3"]), ("t2", &["b1", "c2"]), ("t3", &["c1"]), ("t4", &["d1"])]),
    ];
    for (p, r, at, rows) in cases {
        let mut n = three();
        assert!(n.move_page(p, r, at), "{p} into {r} at {at}");
        assert_eq!(shape(&n), want(rows), "{p} into {r} at {at}");
        assert_eq!(n.page(p), Some(&page(p, Kind::Page)), "{p} moved whole");
    }
}
```

A place past the end of the row is its last place, as `move_row` clamps
its own. This fails if a large place panics, or puts the page anywhere but
last.

```rust
#[test]
fn joining_past_the_end_puts_the_page_last() {
    for at in [3, 4, 99] {
        let mut n = three();
        assert!(n.move_page("b1", "t3", at), "at {at}");
        assert_eq!(page_ids(get(&n, "t3")), ["c1", "c2", "b1"], "at {at}");
    }
}
```

When the moved page was the selected row's only page, that row disappears,
the row it joined becomes selected, and the focus is on the moved page.
This fails if the selection is left on the row that went, which would leave
nothing shown.

```rust
#[test]
fn joining_from_the_selected_single_row_selects_its_new_row() {
    for at in 0..=2 {
        let mut n = three();
        assert!(n.select("t2"));
        assert!(n.move_page("b1", "t3", at));
        assert_eq!(n.selected(), Some("t3"), "at {at}");
        assert_eq!((focus(&n), focused(&n).as_deref()), (at, Some("b1")), "at {at}");
    }
}
```

Joining is refused, with nothing changed, into a full row (D179: a full row
only offers above and below), and with an unknown page or row. The positive control is that after all of them a
join still succeeds. This fails if any of these checks is dropped from
`move_page`, or if a refused move changes something before refusing.

```rust
#[test]
fn joining_is_refused_where_it_cannot_apply() {
    let mut n = three();
    assert!(n.select("t3"));
    n.click(1);
    let before = snap(&n);
    let refused = [
        ("b1", "t1", 1), // into the full row
        ("c2", "t1", 3), // into the full row, at its end
        ("x9", "t2", 0), // unknown page
        ("b1", "x9", 0), // unknown row
    ];
    for (p, r, at) in refused {
        assert!(!n.move_page(p, r, at), "move_page({p}, {r}, {at})");
        assert_eq!(snap(&n), before, "move_page({p}, {r}, {at})");
    }
    assert!(n.move_page("b1", "t3", 0));
}
```

### Reordering a row (D178)

`move_page` with the page's own row moves it to place `at` within the row,
counted in the row as it ends up, as `move_row`'s place is: every page of
a pair and of a row of three is moved to every place. The row keeps its
id and its other pages in their order, and nothing else changes. A place
past the end is the last. This fails if a reorder is refused, as a join
into a full row is, if it is read as "insert before", or if it touches
another row.

```rust
#[test]
fn a_page_moves_to_any_place_in_its_own_row() {
    let cases: [(&str, &[&str]); 2] = [("t3", &["c1", "c2"]), ("t1", &["a1", "a2", "a3"])];
    for (r, ids) in cases {
        for from in 0..ids.len() {
            for at in 0..ids.len() + 2 {
                let mut order: Vec<&str> = ids.to_vec();
                let p = order.remove(from);
                order.insert(at.min(order.len()), p);
                let mut n = three();
                let mut others = shape(&n);
                others.retain(|(id, _)| id != r);
                assert!(n.move_page(p, r, at), "{p} to {at} in {r}");
                assert_eq!(page_ids(get(&n, r)), order, "{p} to {at} in {r}");
                let mut rest = shape(&n);
                rest.retain(|(id, _)| id != r);
                assert_eq!(rest, others, "{p} to {at} in {r}: other rows");
                assert_eq!(row_ids(&n), row_ids(&three()), "{p} to {at} in {r}: the rows' order");
            }
        }
    }
}
```

The moves the Human tried on the Mac (T1, round 2), each by name: in a row
of three a page one place right, one place left, and to the end; in a pair
the first page to the end; and a page from another row into the third
place of a pair. Each is the `move_page` the pane sends for it, and the row
ends as the move says. This fails if any of these moves, as the pane sends
it, comes out otherwise.

```rust
#[test]
fn the_moves_tried_on_the_mac_each_come_out_as_dropped() {
    let cases: [(&str, &str, &str, usize, &[&str]); 6] = [
        ("one right", "a1", "t1", 1, &["a2", "a1", "a3"]),
        ("one right, from the middle", "a2", "t1", 2, &["a1", "a3", "a2"]),
        ("one left", "a3", "t1", 1, &["a1", "a3", "a2"]),
        ("to the end", "a1", "t1", 2, &["a2", "a3", "a1"]),
        ("a pair's first to the end", "c1", "t3", 1, &["c2", "c1"]),
        ("into the third place of a pair", "b1", "t3", 2, &["c1", "c2", "b1"]),
    ];
    for (name, page, row, at, want) in cases {
        let mut n = three();
        assert!(n.move_page(page, row, at), "{name}");
        assert_eq!(page_ids(get(&n, row)), want.iter().map(|s| s.to_string()).collect::<Vec<_>>(), "{name}");
    }
}
```

A single row's page moved within its own row stays where it is: the call
changes nothing.

```rust
#[test]
fn a_single_rows_page_moved_within_its_row_changes_nothing() {
    let mut n = three();
    assert!(n.select("t2"));
    let before = snap(&n);
    for at in 0..3 {
        n.move_page("b1", "t2", at);
        assert_eq!(snap(&n), before, "at {at}");
    }
}
```

### Leaving a row (D179)

`move_out(page, to)` takes a page out of its row into a new row of its own
at place `to` of the list, counted in the list as it ends up, as
`move_row`'s place is. The new row has a new id and is loose, as the old
row is; the old row keeps its other pages, in order, and its id. Here a
page leaves a pair and a row of three, from each place, into the gaps
above, between and below other rows, and right next to its own row. This
fails if the new row goes anywhere else, reuses an id, lands in a section,
or if the pages left behind change order.

```rust
#[test]
fn leaving_a_row_makes_a_new_row_at_the_place_given() {
    let cases: [(&str, usize, Shape); 6] = [
        ("a1", 0, &[("*", &["a1"]), ("t1", &["a2", "a3"]), ("t2", &["b1"]), ("t3", &["c1", "c2"]), ("t4", &["d1"])]),
        ("a2", 1, &[("t1", &["a1", "a3"]), ("*", &["a2"]), ("t2", &["b1"]), ("t3", &["c1", "c2"]), ("t4", &["d1"])]),
        ("a3", 3, &[("t1", &["a1", "a2"]), ("t2", &["b1"]), ("t3", &["c1", "c2"]), ("*", &["a3"]), ("t4", &["d1"])]),
        ("c1", 0, &[("*", &["c1"]), ("t1", &["a1", "a2", "a3"]), ("t2", &["b1"]), ("t3", &["c2"]), ("t4", &["d1"])]),
        ("c2", 2, &[("t1", &["a1", "a2", "a3"]), ("t2", &["b1"]), ("*", &["c2"]), ("t3", &["c1"]), ("t4", &["d1"])]),
        ("c2", 3, &[("t1", &["a1", "a2", "a3"]), ("t2", &["b1"]), ("t3", &["c1"]), ("*", &["c2"]), ("t4", &["d1"])]),
    ];
    for (p, to, rows) in cases {
        let mut n = three();
        let ids_before: HashSet<String> = row_ids(&n).into_iter().chain(all_page_ids(&n)).collect();
        assert!(n.move_out(p, to), "{p} out to {to}");
        let got = shape(&n);
        let new = &got[rows.iter().position(|(r, _)| *r == "*").unwrap()].0;
        assert!(!ids_before.contains(new), "{p} out to {to}: the new row's id {new} is new");
        let rows: Vec<(&str, &[&str])> = rows.iter().map(|(r, ps)| (if *r == "*" { new.as_str() } else { *r }, *ps)).collect();
        assert_eq!(got, want(&rows), "{p} out to {to}");
        assert_eq!(section_of(&n, new), None, "{p} out to {to}: loose, as the old row");
    }

    // In a section, the new row is in it too.
    let mut n = Navigator::from_items(vec![section("s5", "Local", vec![row("t5", page("e1", Kind::Page), Some(page("e2", Kind::Page)))])]);
    assert!(n.move_out("e2", 1));
    assert_eq!(section_of(&n, &n.rows()[1].id).as_deref(), Some("s5"));
    assert_eq!(page_ids(n.rows()[1]), ["e2"]);
}
```

A page alone in its row, moved out, moves its row: the row keeps its id,
and the list is as `move_row` would leave it. A place past the end is the
last. Unknown pages are refused. This fails if a lone page's row is
replaced by a new one, or left behind empty.

```rust
#[test]
fn a_lone_page_moved_out_moves_its_row() {
    for to in [0, 2, 3, 99] {
        let mut n = three();
        let mut m = three();
        assert!(n.move_out("b1", to), "to {to}");
        assert!(m.move_row("t2", to));
        assert_eq!(shape(&n), shape(&m), "to {to}");
    }
    let mut n = three();
    let before = snap(&n);
    assert!(!n.move_out("x9", 0));
    assert_eq!(snap(&n), before);
}
```

### The focus follows moves

When a page of the selected row moves within it, the moved page has the
focus at its new place, as a page moved into the selected row does
(`joining_the_selected_row_focuses_the_moved_page`): the focus is on a
page, not a place, so the focused page reordered keeps it, and another page
reordered takes it, as the page last acted on (D38). This fails if the
focus stays on a place after its page has moved, or if a reorder of the
selected row moves the selection.

```rust
#[test]
fn the_focus_follows_a_reordered_page() {
    for clicked in 0..3 {
        for (from, at) in [(0, 2), (2, 0), (1, 2), (1, 0), (0, 1)] {
            let mut n = three();
            assert!(n.select("t1"));
            n.click(clicked);
            let moved = get(&n, "t1").pages[from].id.clone();
            assert!(n.move_page(&moved, "t1", at));
            let case = format!("{clicked} clicked, {from} to {at}");
            assert_eq!(n.selected(), Some("t1"), "{case}");
            assert_eq!(focused(&n), Some(moved.clone()), "{case}: the moved page has the focus");
            assert_eq!(focus(&n), at, "{case}");
        }
    }
}
```

When a page leaves the selected row, into another row or out into a new
one, and the row still has pages, it stays selected (as pairing out of a
pair did). The focus stays on its page if that page is still in the row,
at the page's new place; if the focused page is the one that left, the
focus is on the page now at its place, or on the last if it was last, as a
close leaves it. This fails if the selection follows the page out, or the
focus is left on a place the row no longer has, or on the wrong page.

```rust
#[test]
fn leaving_the_selected_row_keeps_it_selected() {
    // (clicked, leaving, the page focused after)
    let cases = [(0, "a1", "a2"), (1, "a2", "a3"), (2, "a3", "a2"), (2, "a1", "a3"), (0, "a3", "a1"), (1, "a1", "a2")];
    for (clicked, leaving, after) in cases {
        for how in ["into t2", "out"] {
            let mut n = three();
            assert!(n.select("t1"));
            n.click(clicked);
            assert!(if how == "out" { n.move_out(leaving, 1) } else { n.move_page(leaving, "t2", 1) });
            let case = format!("{clicked} clicked, {leaving} {how}");
            assert_eq!(n.selected(), Some("t1"), "{case}");
            assert_eq!(focused(&n).as_deref(), Some(after), "{case}");
            assert_eq!(get(&n, "t1").pages[focus(&n)].id, after, "{case}");
        }
    }
}
```

A selected row whose only page leaves into a new row is the same row,
moved (`a_lone_page_moved_out_moves_its_row`), so it stays selected,
focused on its page. Another row selected stays selected through any page
moving out, with its focus. This fails if moving a page out moves the
selection of a row it didn't come from.

```rust
#[test]
fn moving_out_keeps_the_selection_by_row() {
    let mut n = three();
    assert!(n.select("t2"));
    assert!(n.move_out("b1", 0));
    assert_eq!((n.selected(), focused(&n).as_deref()), (Some("t2"), Some("b1")));

    let mut n = three();
    assert!(n.select("t3"));
    n.click(1);
    assert!(n.move_out("a2", 3));
    assert_eq!((n.selected(), focus(&n), focused(&n).as_deref()), (Some("t3"), 1, Some("c2")));
}
```

### New pages from a page

A new page goes in a new row right after its opener's row, in its section,
with the id it was given and the address, selected and focused: from the
right half of a pair too, and the right row however many there are. An
opener that is gone changes nothing. This fails if the row goes anywhere
else, takes another section or id, or isn't the one selected.

```rust
#[test]
fn a_new_page_goes_in_a_row_after_its_opener() {
    let mut n = sample();
    assert!(n.select("r4"));
    let id = n.ids().take();
    assert!(n.open_after("e2", id.clone(), "https://new.example/"));
    let new = n.rows()[3].clone();
    assert_eq!(row_ids(&n)[..3], ["r1", "r4", "r2"]);
    assert_eq!(row_ids(&n)[4..], ["r3"]);
    assert_eq!(section_of(&n, &new.id).as_deref(), Some("s1"));
    assert_eq!((new.pages[0].id.as_str(), new.pages[0].url.as_str(), new.pages.len() == 1), (id.as_str(), "https://new.example/", true));
    assert_eq!(n.selected(), Some(new.id.as_str()));
    assert_eq!(focused(&n), Some(id));

    let before = row_ids(&n);
    let lost = n.ids().take();
    assert!(!n.open_after("gone", lost, "https://lost.example/"));
    assert_eq!(row_ids(&n), before);
    assert_eq!(n.selected(), Some(new.id.as_str()));
}
```

### Closing

Closing a single row's page removes the row; closing one page of a pair
leaves the other as a single row in the same place. A closed page is gone.
This fails if an empty row is left, the other page of a pair is lost, or a
closed page can be closed again.

```rust
#[test]
fn closing_removes_the_page_and_an_empty_row() {
    let mut n = sample();
    assert!(n.close("p2"));
    assert_eq!(row_ids(&n), ["r1", "r2", "r3"]);
    assert!(n.close("e1"));
    assert_eq!(row_ids(&n), ["r1", "r2", "r3"]);
    assert_eq!(get(&n, "r2").pages[0], page("e2", Kind::Page));
    assert!(get(&n, "r2").pages.len() == 1);
    assert!(!n.close("p2"), "a closed page is gone");
}
```

Closing a page of a row of three, at each place, leaves the other two in
the row in their order, the row keeping its id and its place. With the row
selected, the focus stays on its page if that page is still there, and if
the focused page closed, it goes to the page now at its place, or the last
if it was last: the neighbour, as tabs do (Q27), within the row. This fails
if a close from a row of three reorders, loses or moves the pages left, or
leaves the focus on a place the row no longer has.

```rust
#[test]
fn closing_a_page_of_a_row_of_three_keeps_the_other_two() {
    for (closing, left) in [("a1", ["a2", "a3"]), ("a2", ["a1", "a3"]), ("a3", ["a1", "a2"])] {
        let mut n = three();
        assert!(n.close(closing));
        assert_eq!(row_ids(&n), row_ids(&three()), "{closing}");
        assert_eq!(page_ids(get(&n, "t1")), left, "{closing}");
    }
    // (clicked, closing, the page focused after)
    let cases = [(0, "a1", "a2"), (1, "a2", "a3"), (2, "a3", "a2"), (0, "a2", "a1"), (2, "a1", "a3"), (1, "a3", "a2")];
    for (clicked, closing, after) in cases {
        let mut n = three();
        assert!(n.select("t1"));
        n.click(clicked);
        assert!(n.close(closing));
        assert_eq!(n.selected(), Some("t1"), "{clicked} clicked, {closing} closed");
        assert_eq!(focused(&n).as_deref(), Some(after), "{clicked} clicked, {closing} closed");
    }
}
```

When the selected row disappears, a neighbouring row is selected, as tabs
do (Q27): the next row, or the previous if it was the last, with the focus
on its first page, even if another was clicked before; with no rows left,
nothing is (the empty view, D54). The controls: closing a page in another
row leaves the selection alone, focus and all; closing one page of the
selected pair keeps it selected; and with nothing selected (as at launch)
a close selects nothing. This fails if the selection outlives its row
(which `focus_at` would then fail to find), goes to nothing while rows
are left, goes to a row other than the next (or the previous for the
last), or keeps a stale place.

```rust
#[test]
fn closing_the_selected_row_selects_a_neighbour() {
    let mut n = sample();
    assert!(n.close("p2"));
    assert_eq!(n.selected(), None, "nothing was selected: a close selects nothing");

    let mut n = sample();
    assert!(n.select("r2"));
    n.click(1);
    assert!(n.close("p2"));
    assert_eq!((n.selected(), focus(&n)), (Some("r2"), 1), "a close in another row");
    assert!(n.close("e1"));
    assert_eq!((n.selected(), focused(&n).as_deref()), (Some("r2"), Some("e2")), "half the selected pair");
    assert!(n.close("e2"));
    assert_eq!((n.selected(), focus(&n)), (Some("r3"), 0), "the next row");
    assert!(n.close("e3"));
    assert_eq!((n.selected(), focus(&n)), (Some("r1"), 0), "the previous row, as the last went");
    assert!(n.close("p1"));
    assert_eq!(n.selected(), None, "no rows left: the empty view");
    assert!(n.focused_page().is_none());

    let mut n = sample();
    assert!(n.select("r4"));
    assert!(n.close("p2"));
    assert_eq!((n.selected(), focused(&n).as_deref()), (Some("r2"), Some("e1")), "the next row, a pair, on its left");
}
```

A page that closes itself (`close_itself`, `window.close()`) selects its
opener's row instead, if the page was a new page from a page (D126) whose
opener is still in the rows, with the focus on the opener's page (Q27).
The opener is in the row before the pop-up's, so the neighbour rule alone
would pick another row. The controls: an opener that has gone gives the
neighbour; a user's close of the pop-up (`close`) gives the neighbour,
not the opener; a pop-up that closes itself while another row is
selected changes nothing; and a page with no opener closing itself gives
the neighbour. This fails if the opener is forgotten, the wrong page is
focused, a gone opener is selected, or a pop-up's close moves a selection
that wasn't on it.

```rust
#[test]
fn a_page_closing_itself_selects_its_openers_row() {
    let opened = |n: &mut Navigator, opener: &str| {
        let id = n.ids().take();
        assert!(n.open_after(opener, id.clone(), ""));
        id
    };

    let mut n = sample();
    assert!(n.select("r2"));
    let popup = opened(&mut n, "e2");
    assert!(n.close_itself(&popup));
    assert_eq!((n.selected(), focused(&n).as_deref()), (Some("r2"), Some("e2")), "the opener's row, on its half");

    let mut n = sample();
    let popup = opened(&mut n, "p2");
    assert!(n.close("p2"));
    assert!(n.close_itself(&popup));
    assert_eq!((n.selected(), focus(&n)), (Some("r2"), 0), "the opener gone: the next row");

    let mut n = sample();
    let popup = opened(&mut n, "p2");
    assert!(n.close(&popup));
    assert_eq!(n.selected(), Some("r2"), "the user's close: the next row, not the opener's");

    let mut n = sample();
    let popup = opened(&mut n, "e3");
    assert!(n.select("r1"));
    assert!(n.close_itself(&popup));
    assert_eq!(n.selected(), Some("r1"), "another row selected: left alone");

    let mut n = sample();
    assert!(n.select("r4"));
    assert!(n.close_itself("p2"));
    assert_eq!(n.selected(), Some("r2"), "no opener: the next row");
    assert!(!n.close_itself("p2"), "a closed page is gone");
}
```

A page closing, however it closes, is forgotten as a new page from a page:
`openers` holds only pages still in the rows, so it doesn't grow with
every pop-up a session opens and closes. A pop-up moved into another row
that closes itself leaves the selection on that row, on what is left of it,
since the row doesn't go. This fails if a close leaves the page's entry
in `openers` (by the user's close, a close of itself, or from a pair), or
if a pop-up moved away, closing itself, moves the selection to its
opener's row.

```rust
#[test]
fn a_closed_page_is_forgotten_as_an_opened_one() {
    let mut n = sample();
    let mut opened = |opener: &str| {
        let id = n.ids().take();
        assert!(n.open_after(opener, id.clone(), ""));
        id
    };
    let (a, b, c) = (opened("p2"), opened("e2"), opened("e2"));
    assert_eq!(n.openers.len(), 3);
    assert!(n.close(&a));
    assert!(n.close_itself(&b));
    assert!(n.select("r3"));
    assert!(n.move_page(&c, "r3", 1));
    assert!(n.close_itself(&c));
    assert_eq!((n.selected(), focused(&n).as_deref()), (Some("r3"), Some("e3")), "moved away: the row it was in");
    assert!(n.openers.is_empty(), "closed pages still in openers: {:?}", n.openers);
}
```

### The keys' operations (D166, M5 part 2 T4)

The browser's keys act on the rows through four operations of their own,
written here before their code, against this shape:

- `select_next(forward)` is Next row (`true`) and Previous row
  (`false`): the row after or before the selected one in the list's one
  order, wrapping round at either end, as tabs do; with nothing selected,
  the first row or the last. Its focus is on its first page, as `select`
  puts it. It says whether the selection changed.
- `reopen()` is Reopen closed row: the last web page the user closed
  (`close`), back with its address and title, under a new id. It goes
  back into the row it left, at its old place (clamped), if that row is
  still there with room; into a new row of its own right after that row
  if it is there but full; and if it has gone, into a new row of its own
  at the row's old place in its section, or in the list if it was loose,
  and where a new loose row goes if its section has gone. Either way it
  is selected and focused. A
  page that closed itself (`close_itself`), a terminal and a launcher
  aren't kept: a terminal's shell can't come back, and a launcher holds
  nothing. Only the last `REOPEN_DEPTH` closes are kept, in memory only;
  `can_reopen` says whether any is. It gives the reopened page's id.
- `home(id)` is Home (D169, before T7 builds its button and its
  setting): the page `id`, a web page or a terminal, becomes the
  launcher in its place, keeping its id; a launcher stays as it is
  (false).
- `open_behind(opener, url, title)` is a middle-click or a Ctrl/⌘-click on a
  link (D126, D218): a new web page of `url` in a single row after the opener's
  row, and after the rows the opener has already opened, so the order of
  the clicks is kept, beside the opener's row in its section; nothing
  else changes, the
  selection and the focus included, so the row waits, unloaded, until the
  user selects it. `title` is the link's text, kept bounded, and empty
  when the click carried none. Its page is recorded as opened by the opener
  (`openers`), as a page's new page is. It gives the new page's id, page
  id first, or none if the opener is gone.

Next and Previous go round the rows in their order and wrap at the ends,
each putting the focus on the row's first page; with nothing selected,
Next is the first row and Previous the last; with one row selected there
is nowhere to go, and with none there is nothing at all. This fails if
the rows are walked in another order, the ends don't wrap, the focus
keeps the old row's place, or a no-op reports a change.

```rust
#[test]
fn next_and_previous_row_go_round_the_rows() {
    let mut n = sample();
    assert!(n.select_next(true), "nothing selected: Next is the first row");
    assert_eq!(n.selected(), Some("r1"));
    let mut seen = vec![];
    for _ in 0..4 {
        assert!(n.select_next(true));
        seen.push(n.selected().unwrap().to_string());
    }
    assert_eq!(seen, ["r4", "r2", "r3", "r1"], "Next walks the one order and wraps");
    let mut seen = vec![];
    for _ in 0..4 {
        assert!(n.select_next(false));
        seen.push(n.selected().unwrap().to_string());
    }
    assert_eq!(seen, ["r3", "r2", "r4", "r1"], "Previous walks back and wraps");

    let mut n = sample();
    assert!(n.select_next(false), "nothing selected: Previous is the last row");
    assert_eq!(n.selected(), Some("r3"));

    let mut n = sample();
    assert!(n.select("r4"));
    assert!(n.select_next(true));
    n.click(1);
    assert_eq!(focused(&n).as_deref(), Some("e2"));
    assert!(n.select_next(false) && n.select_next(true));
    assert_eq!((n.selected(), focus(&n)), (Some("r2"), 0), "the focus is on the row's first page");

    let mut n = Navigator::from_rows(vec![row("x1", page("x2", Kind::Page), None)]);
    assert!(n.select("x1"));
    let before = snap(&n);
    assert!(!n.select_next(true) && !n.select_next(false), "one row selected: nowhere to go");
    assert_eq!(snap(&n), before);
    let mut n = Navigator::new();
    assert!(!n.select_next(true) && !n.select_next(false), "no rows");
}
```

A web page the user closed comes back with its address and title, as a
new page, into the row it left at its old place while that row is still
there with room, selected and focused there. Before it comes back,
`next_reopen` names its old id, which main carries its mark from. This
fails if it comes back elsewhere, under its old id (which the stack, not
the rows, still holds), unselected, or without its address, or if
`next_reopen` names another page than the one that comes back.

```rust
#[test]
fn a_closed_page_reopens_in_its_row() {
    let mut n = three();
    assert!(n.select("t2"));
    assert!(!n.can_reopen(), "nothing closed yet");
    assert_eq!(n.next_reopen(), None);
    assert!(n.close("a2"));
    assert!(n.can_reopen());
    assert_eq!(n.next_reopen(), Some("a2"), "the page that comes back next");
    let id = n.reopen().expect("a2 reopens");
    assert_ne!(id, "a2", "a new id");
    assert_eq!(page_ids(get(&n, "t1")), ["a1", id.as_str(), "a3"], "back at its place in t1");
    assert_eq!((n.selected(), focused(&n)), (Some("t1"), Some(id.clone())), "selected and focused");
    let p = n.page(&id).unwrap();
    assert_eq!((p.url.as_str(), p.title.as_str(), p.kind), ("https://a2.example/", "a2", Kind::Page));
    assert!(!n.can_reopen(), "reopened: the stack is empty");
    assert_eq!(n.next_reopen(), None);
    assert_eq!(n.reopen(), None);

    let mut n = three();
    assert!(n.close("a3") && n.close("a2"));
    assert_eq!(n.next_reopen(), Some("a2"), "the last closed first");
    n.reopen();
    assert_eq!(n.next_reopen(), Some("a3"));
    let a3 = n.reopen().unwrap();
    assert_eq!(n.page(&a3).unwrap().url, "https://a3.example/", "the page it named came back");
}
```

A page whose row has gone with it (it was alone there) comes back as a
row of its own at the row's old place, in its section if it was in one
(even a section left empty), or loose; one whose row is full again comes
back in a new row right after it. This fails if a reopened page is
pushed into a full row, put at the end, or put outside its section.

```rust
#[test]
fn a_closed_page_whose_row_is_gone_or_full_reopens_as_a_row_of_its_own() {
    let mut n = three();
    assert!(n.close("b1"));
    let id = n.reopen().unwrap();
    let rows = row_ids(&n);
    assert_eq!(rows.len(), 4);
    assert_eq!(rows[0], "t1");
    assert_eq!(page_ids(n.rows()[1]), [id.as_str()], "a row of its own at t2's old place");
    assert_ne!(rows[1], "t2", "a new row, with a new id");
    assert_eq!(n.selected(), Some(rows[1].as_str()));

    let mut n = three();
    assert!(n.close("a1"));
    assert!(n.move_page("c1", "t1", 0), "t1 is full again");
    let id = n.reopen().unwrap();
    assert_eq!(page_ids(n.rows()[0]), ["c1", "a2", "a3"], "the full row is left as it is");
    assert_eq!(page_ids(n.rows()[1]), [id.as_str()], "a new row right after t1");

    let mut n = three();
    assert!(n.close("d1"));
    assert!(n.close("c1") && n.close("c2") && n.close("b1"));
    while n.can_reopen() {
        n.reopen();
    }
    let d1 = n.rows().iter().find(|r| r.pages[0].url == "https://d1.example/").unwrap().id.clone();
    assert_eq!(section_of(&n, &d1).as_deref(), Some("s2"), "d1 is back in its section, left empty by the close");
    assert_eq!(section_rows(&n, "s2"), [d1]);
    assert_eq!(n.rows().len(), 5);
    assert_eq!(n.items().iter().filter(|i| matches!(i, Item::Row(_))).count(), 4, "the others back loose");
}
```

The last closes come back last first; only `REOPEN_DEPTH` are kept, and
pages that closed themselves, terminals and launchers aren't kept at all.
This fails if the order is first closed first, the stack grows without
bound, or a page that closed itself or a terminal can be reopened.

```rust
#[test]
fn only_the_users_last_closed_web_pages_reopen_last_first() {
    let mut n = three();
    assert!(n.close("a1") && n.close("b1"));
    let second = n.reopen().unwrap();
    let first = n.reopen().unwrap();
    assert_eq!(n.page(&second).unwrap().url, "https://b1.example/", "the last closed comes back first");
    assert_eq!(n.page(&first).unwrap().url, "https://a1.example/");

    let mut n = sample();
    assert!(n.close("p1"), "a terminal");
    let launcher = n.new_launcher();
    assert!(n.close(&launcher), "a launcher");
    assert!(n.close_itself("e3"), "a page closing itself");
    assert!(!n.can_reopen(), "none of them is kept");

    let mut n = Navigator::from_items(vec![loose(row_with("e10", vec![md("e1", "mako-new:1"), md("e2", "mako-new:1")]))]);
    assert!(n.close("e2") && n.close("e1"), "a new document, both halves of its split");
    assert!(!n.can_reopen(), "a new document isn't kept: its text went with it");

    let pages: Vec<Page> = (1..=REOPEN_DEPTH + 3).map(|i| page(&format!("q{i}"), Kind::Page)).collect();
    let rows = pages.into_iter().enumerate().map(|(i, p)| row(&format!("s{i}"), p, None)).collect();
    let mut n = Navigator::from_rows(rows);
    for i in 1..=REOPEN_DEPTH + 3 {
        assert!(n.close(&format!("q{i}")));
    }
    let mut back = vec![];
    while let Some(id) = n.reopen() {
        back.push(n.page(&id).unwrap().title.clone());
    }
    assert_eq!(back.len(), REOPEN_DEPTH, "only the last {REOPEN_DEPTH}");
    assert_eq!(back.first().map(String::as_str), Some(format!("q{}", REOPEN_DEPTH + 3).as_str()));
}
```

A link opened behind goes in a single row right after its opener's row,
in the opener's section, and a second after the first, so they keep the
order of the clicks; the selection and the focus don't move, so the new
rows wait, unloaded (D126, D218). The link's text is the page's title
until it loads, and a blank text stays blank. Its opener is recorded. An
unknown opener opens nothing. This fails if the row is selected, put
elsewhere, put before an earlier one from the same opener, put in
another section, or keeps a title the click did not carry.

```rust
#[test]
fn a_link_opened_behind_waits_in_a_row_after_its_opener() {
    let mut n = sample();
    assert!(n.select("r2"));
    n.click(1);
    let before = (n.selected().map(str::to_string), focused(&n));
    let a = n.open_behind("e2", "https://a.example/", "Alpha").expect("opened");
    let b = n.open_behind("e2", "https://b.example/", "  ").expect("opened");
    let rows = n.rows();
    let at = rows.iter().position(|r| r.id == "r2").unwrap();
    assert_eq!(page_ids(rows[at + 1]), [a.as_str()]);
    assert_eq!(page_ids(rows[at + 2]), [b.as_str()], "in the order of the clicks");
    assert_eq!((section_of(&n, &rows[at + 1].id), section_of(&n, &rows[at + 2].id)), (Some("s1".into()), Some("s1".into())));
    assert_eq!(rows[at + 3].id, "r3");
    assert_eq!((n.selected().map(str::to_string), focused(&n)), before, "the selection and focus stay");
    let p = n.page(&a).unwrap();
    assert_eq!((p.kind, p.url.as_str(), p.title.as_str()), (Kind::Page, "https://a.example/", "Alpha"));
    assert_eq!(n.page(&b).unwrap().title, "", "a blank link text stays blank");
    assert_eq!(n.openers.get(&a).map(String::as_str), Some("e2"));
    assert_eq!(n.open_behind("nope", "https://c.example/", "Gone"), None);
}
```

A link's text that arrives after its row (`name_behind`) names only the
untitled, unloaded pages its own view opened behind with that address.
The same address opened behind by another view, a page already titled,
and one with a view keep what they have; an empty text changes nothing.
This fails if a label from one view renames a page another view opened
(the review of W2 task 5), or one already titled or loaded.

```rust
#[test]
fn a_late_link_text_names_only_what_its_own_view_opened_behind() {
    let mut n = sample();
    let url = "https://a.example/";
    let mine = n.open_behind("e2", url, "").expect("opened");
    let theirs = n.open_behind("e1", url, "").expect("opened");
    let loaded = n.open_behind("e2", url, "").expect("opened");
    let titled = n.open_behind("e2", url, "Kept").expect("opened");
    assert!(!n.name_behind("e2", url, "  ", |_| false), "an empty text changes nothing");
    assert!(!n.name_behind("e3", url, "Other", |_| false), "a view that opened none of them names none");
    assert_eq!(n.page(&mine).unwrap().title, "");
    assert!(n.name_behind("e2", url, "Alpha", |p| p == loaded));
    assert_eq!(n.page(&mine).unwrap().title, "Alpha");
    assert_eq!(n.page(&theirs).unwrap().title, "", "another view's page keeps its name");
    assert_eq!(n.page(&loaded).unwrap().title, "", "a loaded page waits for its own");
    assert_eq!(n.page(&titled).unwrap().title, "Kept");
}
```

A lane dropped in from History or Favorites waits the same way (D218):
one row at the place given, in that section or loose, not selected, its
pages in order with the titles they had. A lane of two is the lane
favorite. An unknown section, no pages, or an empty address adds nothing.
This fails if the lane is selected, its pages are reordered, or a refused
drop changes the rows.

```rust
#[test]
fn a_dropped_lane_waits_unloaded_where_it_was_put() {
    let mut n = sample();
    assert!(n.select("r1"));
    let before = n.selected().map(str::to_string);
    let pages = [("https://lane.example/a".into(), "Alpha".into()), ("https://lane.example/b".into(), "Beta".into())];
    assert!(n.add_unloaded(Some("s1"), 1, &pages));
    let added = n.rows().iter().find(|r| r.pages.iter().any(|p| p.url == "https://lane.example/a")).unwrap().id.clone();
    assert_eq!(section_rows(&n, "s1")[1], added, "between the section's rows");
    let got: Vec<(Kind, String)> = n
        .rows()
        .into_iter()
        .find(|r| r.id == added)
        .unwrap()
        .pages
        .iter()
        .map(|p| (p.kind, p.title.clone()))
        .collect();
    assert_eq!(got, vec![(Kind::Page, "Alpha".into()), (Kind::Page, "Beta".into())]);
    assert_eq!(n.selected().map(str::to_string), before, "the selection stays");
    let snap = shape(&n);
    assert!(!n.add_unloaded(Some("nope"), 0, &[("https://a.example/".into(), "A".into())]));
    assert!(!n.add_unloaded(None, 0, &[]));
    assert!(!n.add_unloaded(None, 0, &[("".into(), "A".into())]));
    assert_eq!(shape(&n), snap, "a refused drop adds nothing");

    let msg = PaneMessage::AddLane {
        urls: vec!["https://z.example/".into()],
        titles: vec!["Zed".into()],
        section: None,
        at: 0,
    };
    assert!(msg.is_drop());
    assert!(n.apply_drop(&msg));
    assert_eq!(n.rows()[0].pages[0].url, "https://z.example/");
    assert_eq!(n.rows()[0].pages[0].title, "Zed");
    assert_ne!(n.selected(), Some(n.rows()[0].id.as_str()), "the new lane is not selected");
}
```

`added_pages` is the favorite the list holds, titles included, or the
latest history visit of one address (D218). Anything else adds no lane.
This fails if a lane favorite comes back as one page, an older visit
wins, or an address neither list holds is accepted.

```rust
#[test]
fn added_pages_are_the_favorite_or_the_latest_visit() {
    let mut ui = Ui::new(sample(), String::new());
    let pages = [("https://lane.example/a".into(), "Alpha".into()), ("https://lane.example/b".into(), "Beta".into())];
    assert_eq!(ui.favorites.toggle_lane(&pages), Some(true));
    let urls = vec!["https://lane.example/a".into(), "https://lane.example/b".into()];
    assert_eq!(
        ui.added_pages(&urls, &[]),
        Some(vec![("https://lane.example/a".into(), "Alpha".into()), ("https://lane.example/b".into(), "Beta".into())])
    );
    let visits = vec![
        Visit { url: "https://old.example/".into(), title: Some("Old".into()), at: 1 },
        Visit { url: "https://old.example/".into(), title: Some("New".into()), at: 5 },
        Visit { url: "https://none.example/".into(), title: None, at: 3 },
    ];
    assert_eq!(
        ui.added_pages(&["https://old.example/".into()], &visits),
        Some(vec![("https://old.example/".into(), "New".into())])
    );
    assert_eq!(ui.added_pages(&["https://none.example/".into()], &visits), Some(vec![("https://none.example/".into(), String::new())]));
    assert_eq!(ui.added_pages(&["https://missing.example/".into()], &visits), None);
    assert_eq!(ui.added_pages(&["javascript:alert(1)".into()], &[]), None);
}
```

### Ids

Every id, a page's, a row's or a section's, is unique among them all, and
a new id is never one already present. `all_page_ids` and `assert_ids_unique`
are used here and by the random tests below.

```rust
fn all_page_ids(n: &Navigator) -> Vec<String> {
    n.rows().into_iter().flat_map(page_ids).collect()
}
```

```rust
fn assert_ids_unique(n: &Navigator) {
    let pages = all_page_ids(n);
    let unique: HashSet<&String> = pages.iter().collect();
    assert_eq!(unique.len(), pages.len(), "page ids repeat: {pages:?}");
    let rows = row_ids(n);
    let unique: HashSet<&String> = rows.iter().collect();
    assert_eq!(unique.len(), rows.len(), "row ids repeat: {rows:?}");
    let every: Vec<&String> = n.items().iter().flat_map(Item::ids).collect();
    let unique: HashSet<&&String> = every.iter().collect();
    assert_eq!(unique.len(), every.len(), "ids repeat across pages, rows and sections: {every:?}");
}
```

The rows here take ids a counter might reach next, so New, a typed URL and
moving a page out of a pair are each checked against them, twenty times over. This fails if
`from_items` stops counting some ids, a section's say, when it sets
`next`, so a new id repeats a present one.

```rust
#[test]
fn new_ids_never_repeat_present_ones() {
    let mut rows = sample_items();
    for (i, id) in ["1", "2", "e4", "e5", "p3", "p4", "r5", "r6", "t1", "row1", "page1"].iter().enumerate() {
        rows.push(loose(row(&format!("r{}", 10 + i), page(id, Kind::Page), None)));
    }
    rows.push(loose(row("e6", page("x1", Kind::Page), Some(page("x2", Kind::Page)))));
    rows.push(loose(row("3", page("x3", Kind::Page), None)));
    rows.push(section("p5", "x4", vec![row("e7", page("x4", Kind::Page), None)]));
    let mut n = Navigator::from_items(rows);
    assert_ids_unique(&n);

    for _ in 0..20 {
        let pages: HashSet<String> = all_page_ids(&n).into_iter().collect();
        let rows: HashSet<String> = row_ids(&n).into_iter().collect();
        let id = n.new_launcher();
        assert!(!pages.contains(&id), "new launcher reused {id}");
        let new_row = n.selected().unwrap().to_string();
        assert!(!rows.contains(&new_row), "new row reused {new_row}");
        assert_ids_unique(&n);

        // Close it (a neighbour is selected, Q27), then read the rows
        // back as the file does, so nothing is selected (D54), and type: a
        // new page row.
        assert!(n.close(&id));
        n = Navigator::from_items(n.items().to_vec());
        let pages: HashSet<String> = all_page_ids(&n).into_iter().collect();
        let rows: HashSet<String> = row_ids(&n).into_iter().collect();
        let id = n.typed("https://e.example/");
        assert!(!pages.contains(&id), "typed page reused {id}");
        assert!(!rows.contains(n.selected().unwrap()));
        assert_ids_unique(&n);
    }

    let rows: HashSet<String> = row_ids(&n).into_iter().collect();
    assert!(n.move_out("x2", 0));
    assert_ids_unique(&n);
    assert_eq!(row_ids(&n).len(), rows.len() + 1);
    assert!(!rows.contains(&n.rows()[0].id), "the new row reused {}", n.rows()[0].id);
}
```

### Unknown ids

Every operation that takes an id, given one no row or page has, returns
false and changes nothing, and doesn't panic. A click with nothing selected
changes nothing either. Both an empty and a loaded navigator are checked,
the loaded one with and without a selection. The empty string, a different
case, and a near-miss with a space or a slash are unknown ids too. This
fails if any operation acts on an id it didn't find, or panics on one.

```rust
#[test]
fn unknown_ids_change_nothing() {
    for mut n in [Navigator::new(), sample(), {
        let mut n = sample();
        assert!(n.select("r2"));
        n.click(1);
        n
    }] {
        let before = snap(&n);
        if n.selected().is_none() {
            n.click(1);
            n.click(0);
            assert_eq!(snap(&n), before);
        }
        for id in ["x9", "", "R1", "r1 ", "e1/"] {
            assert!(!n.select(id), "select({id:?})");
            assert!(!n.move_row(id, 0), "move_row({id:?})");
            assert!(!n.move_page(id, "r1", 0), "move_page({id:?}, r1)");
            assert!(!n.move_page("p2", id, 0), "move_page(p2, {id:?})");
            assert!(!n.move_out(id, 0), "move_out({id:?})");
            assert!(!n.close(id), "close({id:?})");
            assert_eq!(snap(&n), before, "after {id:?}");
        }
    }
}
```

### Random operations

A fixed-seed sequence of a few thousand random operations, drawn from every
operation above, with ids picked from the current rows, pages and sections
or unknown. After each operation the model's invariants are checked:

- every id, a page's, a row's or a section's, is unique among them all;
- every row holds one to `MAX_PAGES` pages (D177): a row's pages are a
  list, so its type no longer ensures it;
- every row's dividers are the even split (none) or one fewer than its
  pages;
- the selection is a row that exists, or none, and with none `focus` is 0;
- whenever a row is selected, `focus` is one of its places and the focused
  page is the page there, so a single row's focus is 0.

The order of the list is the items' own, so no move can break it, and the
moves by index are drawn at any place, past the ends included.

The generator is a 64-bit linear congruential generator with Knuth's MMIX
constants. Its state is the one field.

```rust
struct Lcg(u64);
```

Its high bits are used, since the low ones of an LCG cycle quickly. `below`
gives a number below `n`, and `place` a place in a row, one past the
largest now and then.

```rust
impl Lcg {
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        self.0 >> 33
    }

    fn below(&mut self, n: usize) -> usize {
        (self.next() % n as u64) as usize
    }

    fn place(&mut self) -> usize {
        self.below(MAX_PAGES + 1)
    }
}
```

`pick` picks one of the given ids, or, one time in ten or when there are
none, an id no row or page has.

```rust
fn pick(rng: &mut Lcg, ids: &[String]) -> String {
    if ids.is_empty() || rng.below(10) == 0 {
        "unknown".to_string()
    } else {
        ids[rng.below(ids.len())].clone()
    }
}
```

`section_ids` is the ids of the sections, in order; `pick_section` picks
one of them, or none (the list), or now and then an unknown one.

```rust
fn section_ids(n: &Navigator) -> Vec<String> {
    n.items().iter().filter(|i| matches!(i, Item::Section(_))).map(|i| i.id().to_string()).collect()
}

fn pick_section(n: &Navigator, rng: &mut Lcg) -> Option<String> {
    if rng.below(3) == 0 { None } else { Some(pick(rng, &section_ids(n))) }
}
```

`check_invariants` checks the invariants above, naming the step.

```rust
fn check_invariants(n: &Navigator, step: usize) {
    assert_ids_unique(n);
    for r in n.rows() {
        assert!((1..=MAX_PAGES).contains(&r.pages.len()), "step {step}: row {} holds {:?}", r.id, page_ids(r));
        assert!(r.dividers.is_empty() || r.dividers.len() + 1 == r.pages.len(), "step {step}: row {} split {:?}", r.id, r.dividers);
    }
    match n.selected() {
        None => assert_eq!(focus(n), 0, "step {step}: nothing selected but the focus is {}", focus(n)),
        Some(sel) => {
            let r = n.rows().into_iter().find(|r| r.id == sel).unwrap_or_else(|| panic!("step {step}: selected {sel} is gone"));
            let f = n.focused_page().unwrap_or_else(|| panic!("step {step}: a row is selected but no page is focused"));
            assert_eq!(r.pages.get(focus(n)), Some(f), "step {step}: focus {} in row {sel} is not the focused page {}", focus(n), f.id);
        }
    }
}
```

`row_of` finds the row holding a page.

```rust
fn row_of<'a>(n: &'a Navigator, page: &str) -> Option<&'a Row> {
    n.rows().into_iter().find(|r| page_ids(r).iter().any(|p| p == page))
}
```

Each operation's result is also checked against what the rules say it
should be, and an operation that returns false must have changed nothing.
New, a typed URL, moving a page and moving one out are checked further, as
their tests above pin them: new rows are loose, first in the list,
a navigated page's title is empty, a moved page lands at its place and the
selection and focus move as stated, and a page moved out of a row of
several is in a new row of its own, in the old row's section, the row it
left keeping its id and its other pages. Deleting a section keeps every
row. This fails on any sequence of operations that breaks an invariant or
a rule, including orders of operations the tests above don't try.

The test is a loop of steps: draw an operation, apply it with the checks of
its own rule, and check the result and the invariants.

```rust
#[test]
fn random_operations_keep_the_invariants() {
    let mut rng = Lcg(0x005e_ed0f_a117_e575);
    // Both samples at once: their ids are distinct.
    let mut n = Navigator::from_items(sample_items().into_iter().chain(three_items()).collect());
    check_invariants(&n, 0);
    let mut sections = 0;
    for step in 1..=6000 {
        let before = snap(&n);
        let rows = row_ids(&n);
        let pages = all_page_ids(&n);
        // Keep the list from growing without bound: past 12 rows, close.
        let op = if rows.len() > 12 { 99 } else { rng.below(15) };
        let (ok, expected) = random_step(&mut n, &mut rng, op, &before, &rows, &pages, step);
        assert_eq!(ok, expected, "step {step}: op {op} returned {ok}");
        if !ok {
            assert_eq!(snap(&n), before, "step {step}: op {op} returned false but changed something");
        }
        check_invariants(&n, step);
        sections += usize::from(n.rows().iter().any(|r| section_of(&n, &r.id).is_some()));
    }
    assert!(sections > 1000, "control: rows were in sections for only {sections} steps");
}
```

One step applies operation `op` to `n`, and returns what the operation
returned with what the rules say it should return. `before`, `rows` and
`pages` are the navigator as it was before the step. The operations whose
rules say more than their result are checked by their own functions, below.

```rust
fn random_step(
    n: &mut Navigator,
    rng: &mut Lcg,
    op: usize,
    before: &Snapshot,
    rows: &[String],
    pages: &[String],
    step: usize,
) -> (bool, bool) {
    match op {
        0 => {
            let r = pick(rng, rows);
            (n.select(&r), rows.contains(&r))
        }
        1 => {
            n.click(rng.place());
            (true, true)
        }
        2 => step_new(n, step),
        3 => step_typed(n, before, step),
        4 => {
            let r = pick(rng, rows);
            let section = n.rows().iter().position(|x| x.id == r).and_then(|_| section_of(n, &r));
            let ok = n.move_row(&r, rng.below(rows.len() + 3));
            if ok {
                assert_eq!(section_of(n, &r), section, "step {step}: a move by index keeps the row's section");
            }
            (ok, rows.contains(&r))
        }
        5 => step_move_page(n, rng, before, rows, pages, step),
        6 => step_move_out(n, rng, before, pages, step),
        8 => step_select_page(n, rng, rows, pages, step),
        7 => {
            // Unknown ids into every operation that takes one.
            let ok = n.select("nope")
                | n.select_page("nope", "nope")
                | n.move_row("nope", 0)
                | n.move_page("nope", "nope", 0)
                | n.move_out("nope", 0)
                | n.move_row_to("nope", None, 0)
                | n.move_out_to("nope", None, 0)
                | n.rename_section("nope", "x")
                | n.set_collapsed("nope", true)
                | n.delete_section("nope")
                | n.move_section("nope", 0)
                | n.close("nope");
            (ok, false)
        }
        9 => step_section(n, rng, before, step),
        10 => {
            let r = pick(rng, rows);
            let section = pick_section(n, rng);
            let expected = rows.contains(&r) && section.as_ref().is_none_or(|s| section_ids(n).contains(s));
            let ok = n.move_row_to(&r, section.as_deref(), rng.below(6));
            if ok {
                assert_eq!(section_of(n, &r), section, "step {step}: {r} into {section:?}");
            }
            (ok, expected)
        }
        11 => {
            let p = pick(rng, pages);
            let section = pick_section(n, rng);
            let expected = pages.contains(&p) && section.as_ref().is_none_or(|s| section_ids(n).contains(s));
            let ok = n.move_out_to(&p, section.as_deref(), rng.below(6));
            if ok {
                let r = row_of(n, &p).unwrap().id.clone();
                assert_eq!(page_ids(get(n, &r)), std::slice::from_ref(&p), "step {step}");
                assert_eq!(section_of(n, &r), section, "step {step}: {p} out into {section:?}");
            }
            (ok, expected)
        }
        12 => {
            let ok = n.select_next(rng.below(2) == 0);
            (ok, ok && n.selected() != before.selected.as_deref())
        }
        13 => {
            let k = n.shown().len();
            let len = if rng.below(4) == 0 { rng.below(3) } else { k.saturating_sub(1) };
            let mut edges: Vec<f64> = (0..len).map(|_| rng.below(1000) as f64 / 1000.0).collect();
            edges.sort_by(f64::total_cmp);
            let expected = k > 0 && len + 1 == k && n.split() != edges;
            (n.set_split(edges), expected)
        }
        _ => {
            let p = pick(rng, pages);
            (n.close(&p), pages.contains(&p))
        }
    }
}
```

A section's operation, one of five: a new one at a random place, with a
name; a rename or a collapse of one, or an unknown one, reporting a change
only when there is one; a delete, which keeps every row and the selection;
or a move.

```rust
fn step_section(n: &mut Navigator, rng: &mut Lcg, before: &Snapshot, step: usize) -> (bool, bool) {
    const NAMES: [&str; 4] = ["Work", " Work ", "", "\u{202e}rtl \"quoted\""];
    let ids = section_ids(n);
    let id = pick(rng, &ids);
    let known = ids.contains(&id);
    let current = n.items().iter().find_map(|i| match i {
        Item::Section(s) if s.id == id => Some(s.clone()),
        _ => None,
    });
    match rng.below(5) {
        0 => {
            let made = n.new_section(rng.below(n.items().len() + 2), NAMES[rng.below(NAMES.len())]);
            assert!(!before.items.iter().flat_map(Item::ids).any(|x| *x == made), "step {step}: {made} is new");
            (true, true)
        }
        1 => {
            let name = NAMES[rng.below(NAMES.len())];
            (n.rename_section(&id, name), current.is_some_and(|s| s.name != bounded_name(name)))
        }
        2 => {
            let collapsed = rng.below(2) == 0;
            (n.set_collapsed(&id, collapsed), current.is_some_and(|s| s.collapsed != collapsed))
        }
        3 => {
            let rows = n.rows().len();
            let ok = n.delete_section(&id);
            assert_eq!(n.rows().len(), rows, "step {step}: deleting a section keeps its rows");
            assert_eq!(n.selected(), before.selected.as_deref(), "step {step}");
            (ok, known)
        }
        _ => (n.move_section(&id, rng.below(n.items().len() + 2)), known),
    }
}
```

A pill's click (`select_page`, D176): a page in the row named ends
focused, with that row selected; any other pair changes nothing. The row
is drawn as often from the page's own row as from any other, so both
cases come up.

```rust
fn step_select_page(n: &mut Navigator, rng: &mut Lcg, rows: &[String], pages: &[String], step: usize) -> (bool, bool) {
    let p = pick(rng, pages);
    let own = row_of(n, &p).map(|r| r.id.clone());
    let r = match own.clone() {
        Some(own) if rng.below(2) == 0 => own,
        _ => pick(rng, rows),
    };
    let ok = n.select_page(&r, &p);
    if ok {
        assert_eq!(focused(n).as_deref(), Some(p.as_str()), "step {step}");
        assert_eq!(n.selected(), Some(r.as_str()), "step {step}");
    }
    (ok, own.as_deref() == Some(r.as_str()))
}
```

New: the new launcher is focused, in the first loose row (D217), which is
selected and is the first item.

```rust
fn step_new(n: &mut Navigator, step: usize) -> (bool, bool) {
    let id = n.new_launcher();
    assert_eq!(focused(n), Some(id), "step {step}");
    let new = first_loose(n, step);
    assert_eq!(n.selected(), Some(new.id.as_str()), "step {step}");
    assert!(matches!(&n.items()[0], Item::Row(r) if r.id == new.id), "step {step}: first in the items");
    (true, true)
}
```

`first_loose` is the first loose row, where a new row goes.

```rust
fn first_loose(n: &Navigator, step: usize) -> &Row {
    n.items()
        .iter()
        .find_map(|i| match i {
            Item::Row(r) => Some(r),
            Item::Section(_) => None,
        })
        .unwrap_or_else(|| panic!("step {step}: no loose row"))
}
```

A typed URL: with a page focused, that page is navigated, with an empty
title, and the selection and the number of rows stay; with nothing selected,
a new row, the first loose row, is selected. Either way the focused page has
the URL.

```rust
fn step_typed(n: &mut Navigator, before: &Snapshot, step: usize) -> (bool, bool) {
    let was = before.focused.clone();
    let page = n.typed("https://r.example/");
    match was {
        Some(f) => {
            assert_eq!(page, f, "step {step}");
            assert_eq!(n.focused_page().unwrap().title, "", "step {step}");
            assert_eq!(n.selected(), before.selected.as_deref(), "step {step}");
            assert_eq!(n.rows().len(), before.items.iter().map(|i| i.rows().len()).sum::<usize>(), "step {step}");
        }
        None => {
            let new = first_loose(n, step);
            assert_eq!(new.pages[0].id, page, "step {step}");
            assert_eq!(n.selected(), Some(new.id.as_str()), "step {step}");
        }
    }
    assert_eq!(n.focused_page().unwrap().url, "https://r.example/", "step {step}");
    (true, true)
}
```

Moving a page: it should succeed exactly when the page and the row exist,
and the row is the page's own (a reorder, D178) or has room (a join,
D179), wherever the two rows are. When it succeeds, the page is at the
place given, clamped to the row's last, and the selection and focus move
as the tests above pin: a page moved within or into the selected row has
the focus, and a selected single row that a page left by joining another
gives the selection to the row it joined.

```rust
fn step_move_page(n: &mut Navigator, rng: &mut Lcg, before: &Snapshot, rows: &[String], pages: &[String], step: usize) -> (bool, bool) {
    let p = pick(rng, pages);
    let r = pick(rng, rows);
    let at = rng.place();
    let from = row_of(n, &p).map(|x| (x.id.clone(), x.pages.len()));
    let expected = match (row_of(n, &p), n.rows().into_iter().find(|x| x.id == r)) {
        (Some(from), Some(into)) => from.id == into.id || into.pages.len() < MAX_PAGES,
        _ => false,
    };
    let ok = n.move_page(&p, &r, at);
    if ok {
        let into = get(n, &r);
        let landed = at.min(into.pages.len() - 1);
        assert_eq!(into.pages[landed].id, p, "step {step}: {p} into {r} at {at}");
        let (from, size) = from.unwrap();
        let selected = before.selected.as_deref();
        if selected == Some(r.as_str()) || (selected == Some(from.as_str()) && size == 1) {
            assert_eq!(n.selected(), Some(r.as_str()), "step {step}");
            assert_eq!(focus(n), landed, "step {step}");
            assert_eq!(focused(n), Some(p.clone()), "step {step}");
        } else if selected == Some(from.as_str()) {
            assert_eq!(n.selected(), Some(from.as_str()), "step {step}: the row it left stays selected");
        } else {
            assert_eq!(n.selected(), selected, "step {step}");
            assert_eq!(focused(n), before.focused, "step {step}");
        }
    }
    (ok, expected)
}
```

Moving a page out by index: it should succeed exactly when the page
exists. When it does, the page is alone in a row in the section of the row
it left, or loose as it was; from a row of several, that row is new, and
the row left keeps its id and its other pages in their order; a lone
page's row is the same row, moved. The selection stays on the row it was
on.

```rust
fn step_move_out(n: &mut Navigator, rng: &mut Lcg, before: &Snapshot, pages: &[String], step: usize) -> (bool, bool) {
    let p = pick(rng, pages);
    let Some(from) = row_of(n, &p).cloned() else {
        return (n.move_out(&p, rng.below(4)), false);
    };
    let section = section_of(n, &from.id);
    let to = rng.below(n.rows().len() + 2);
    let ok = n.move_out(&p, to);
    let new = row_of(n, &p).unwrap();
    assert_eq!(page_ids(new), std::slice::from_ref(&p), "step {step}: {p} out to {to}");
    assert_eq!(section_of(n, &new.id), section, "step {step}");
    if from.pages.len() == 1 {
        assert_eq!(new.id, from.id, "step {step}: a lone page's row moves");
    } else {
        assert!(!before.items.iter().flat_map(Item::ids).any(|x| *x == new.id), "step {step}: the new row's id {} is new", new.id);
        let kept = get(n, &from.id);
        let rest: Vec<String> = page_ids(&from).into_iter().filter(|x| *x != p).collect();
        assert_eq!(page_ids(kept), rest, "step {step}");
    }
    assert_eq!(n.selected(), before.selected.as_deref(), "step {step}");
    (ok, true)
}
```

### Titles and URLs

`set_url` and `set_title` record what a page reports. Each returns whether
the page changed, and `saves` checks every call against the saved text: a
call reports a change exactly when `to_toml` then writes different text. So
every test below also fails if a setter's result disagrees with whether
the saved text changed.

```rust
fn saves(n: &mut Navigator, set: impl FnOnce(&mut Navigator) -> bool) -> bool {
    let before = n.to_toml();
    let changed = set(n);
    assert_eq!(changed, n.to_toml() != before, "the result must say whether the saved text changed");
    changed
}
```

`url_of` and `title_of` read a page's URL and title by id.

```rust
fn url_of(n: &Navigator, id: &str) -> String {
    n.page(id).unwrap().url.clone()
}
```

```rust
fn title_of(n: &Navigator, id: &str) -> String {
    n.page(id).unwrap().title.clone()
}
```

A URL is set on the page with that id, on either side of a row or on a
terminal, and setting the same URL again is no change. This fails if
`set_url` misses the right half or a terminal, reports a change for the same
URL, or changes another page.

```rust
#[test]
fn set_url_sets_the_page_and_only_a_new_value_changes_it() {
    let mut n = sample();
    for id in ["e1", "e2", "p1"] {
        let url = format!("https://new-{id}.example/");
        assert!(saves(&mut n, |n| n.set_url(id, &url)), "{id}");
        assert_eq!(url_of(&n, id), url);
        assert!(!saves(&mut n, |n| n.set_url(id, &url)), "{id}: the same URL again");
    }
    // Only that page changed.
    assert_eq!(url_of(&n, "e3"), "https://e3.example/");
    assert_eq!(url_of(&n, "p2"), "https://p2.example/");
}
```

A URL of `MAX_URL` bytes is kept; one byte more is refused whole, and the
page keeps its old URL. The limit is in bytes: a URL of two-byte characters
is refused at half as many characters. This fails if the limit is off by
one, counted in characters, or applied by cutting the URL.

```rust
#[test]
fn set_url_refuses_a_url_over_the_limit_whole() {
    let mut n = sample();
    let at_limit = format!("https://x.example/{}", "a".repeat(MAX_URL - "https://x.example/".len()));
    assert_eq!(at_limit.len(), MAX_URL);
    assert!(saves(&mut n, |n| n.set_url("e1", &at_limit)));
    assert_eq!(url_of(&n, "e1"), at_limit);
    let over = format!("{at_limit}a");
    assert!(!saves(&mut n, |n| n.set_url("e1", &over)));
    assert_eq!(url_of(&n, "e1"), at_limit, "the old URL is kept");
    let wide = |chars: usize| format!("https://x.example/{}", "é".repeat(chars));
    let fits = (MAX_URL - "https://x.example/".len()) / 2;
    assert_eq!(wide(fits).len(), MAX_URL);
    assert!(saves(&mut n, |n| n.set_url("e2", &wide(fits))));
    assert!(!saves(&mut n, |n| n.set_url("e2", &wide(fits + 1))), "counted in bytes, not characters");
    assert_eq!(url_of(&n, "e2"), wide(fits));
    // Refused whole, not cut: a page with a short URL keeps it, though the
    // long URL's first `MAX_URL` bytes would be a different, valid URL.
    let long = format!("https://y.example/{}", "b".repeat(MAX_URL));
    assert!(!saves(&mut n, |n| n.set_url("e3", &long)));
    assert_eq!(url_of(&n, "e3"), "https://e3.example/");
}
```

An empty URL is refused, and the page keeps its address. This fails if
`set_url` lets a page's address be emptied.

```rust
#[test]
fn set_url_refuses_an_empty_url() {
    let mut n = sample();
    assert!(!saves(&mut n, |n| n.set_url("e1", "")));
    assert_eq!(url_of(&n, "e1"), "https://e1.example/");
    assert!(!n.page("e1").unwrap().is_launcher());
}
```

A title is trimmed, then set; the same title again, with or without the
spaces, is no change. A title that is empty after trimming says the page
now has none (main gives one when a page's load ends with no title, or
the page blanks its own), so the old title goes; a second blank is no
change.
This fails if the title is compared before trimming, or if a blank title
leaves the old page's title in place (the pill that read "Full s…" over
`about:blank`, the Mac, 2026-11-24).

```rust
#[test]
fn set_title_trims_and_only_a_new_value_changes_it() {
    let mut n = sample();
    assert!(saves(&mut n, |n| n.set_title("e2", "  Docs  ")));
    assert_eq!(title_of(&n, "e2"), "Docs");
    assert!(!saves(&mut n, |n| n.set_title("e2", "Docs")));
    assert!(!saves(&mut n, |n| n.set_title("e2", "\tDocs\n")));
    for blank in ["", "   ", "\n\t "] {
        assert!(saves(&mut n, |n| n.set_title("e2", blank)), "{blank:?}");
        assert_eq!(title_of(&n, "e2"), "", "{blank:?}");
        assert!(!saves(&mut n, |n| n.set_title("e2", blank)), "{blank:?} again");
        assert!(saves(&mut n, |n| n.set_title("e2", "Docs")));
    }
    assert!(saves(&mut n, |n| n.set_title("p1", "Terminal")));
    assert_eq!(title_of(&n, "p1"), "Terminal");
    assert_eq!(title_of(&n, "e1"), "e1", "only that page changed");
}
```

Two addresses are one site when their scheme, host and port are the
same, whatever their paths; another host, scheme or port is another
site, and an address with no origin of that kind is no site's. This
fails if an old title is held across sites, or dropped within one.

```rust
#[test]
fn same_site_is_scheme_host_and_port() {
    assert!(same_site("https://bank.example/a", "https://bank.example/b?x#y"));
    assert!(same_site("http://localhost:8080/bright", "http://localhost:8080/download-page"));
    assert!(same_site("https://bank.example/", "https://bank.example:443/"));
    for (a, b) in [
        ("https://bank.example/", "https://evil.example/"),
        ("https://bank.example/", "http://bank.example/"),
        ("http://localhost:8080/", "http://localhost:8081/"),
        ("https://bank.example/", "https://www.bank.example/"),
        ("data:text/html,a", "data:text/html,a"),
        ("about:blank", "about:blank"),
        ("file:///a.html", "file:///b.html"),
        ("", "https://bank.example/"),
    ] {
        assert!(!same_site(a, b), "{a} {b}");
    }
}
```

A title of `MAX_TITLE_CHARS` characters is kept whole; a longer one is cut
to that many characters, counted as characters (two-byte ones here, so a cut
in bytes would differ). The same long title arriving again is no change.
This fails if the title is cut in bytes, or compared before it is cut, so a
long title would count as changed every time it arrives.

```rust
#[test]
fn set_title_cuts_a_long_title_once() {
    let mut n = sample();
    let exact = "t".repeat(MAX_TITLE_CHARS);
    assert!(saves(&mut n, |n| n.set_title("e1", &exact)));
    assert_eq!(title_of(&n, "e1"), exact);
    let long = "é".repeat(MAX_TITLE_CHARS + 50);
    assert!(saves(&mut n, |n| n.set_title("e1", &long)));
    assert_eq!(title_of(&n, "e1"), "é".repeat(MAX_TITLE_CHARS));
    assert!(!saves(&mut n, |n| n.set_title("e1", &long)), "the same long title again");
    assert!(!saves(&mut n, |n| n.set_title("e1", &format!("{long}more"))), "it cuts to the same title");
}
```

An unknown page id is no change, and changes nothing, whatever the value; so
is a row's id, which names no page. This fails if a setter matches a row's
id or an empty id.

```rust
#[test]
fn unknown_pages_are_no_change() {
    let mut n = sample();
    let rows = n.items().to_vec();
    for id in ["e99", "r2", "", "E1"] {
        assert!(!saves(&mut n, |n| n.set_url(id, "https://other.example/")), "{id}");
        assert!(!saves(&mut n, |n| n.set_title(id, "Other")), "{id}");
    }
    assert_eq!(n.items(), rows.as_slice());
}
```

## The address field

These tests check both directions of the address field: which typed text
becomes which URL, and how an engine URL is split for display.

### Typed input

Ordinary input: a name gets `https://`, local apps get `http://`, a typed
scheme is kept (including `http://` for a public host, which the policy will
refuse), and single words, text with spaces and empty text are not
addresses. This fails if the scheme chosen, or the line between an address
and other text, moves for the commonest inputs.

```rust
#[test]
fn typed_input_becomes_a_url() {
    assert_eq!(normalize_input("example.com").as_deref(), Some("https://example.com/"));
    assert_eq!(normalize_input("  example.com/a b ").as_deref(), None);
    assert_eq!(normalize_input("localhost:5173").as_deref(), Some("http://localhost:5173/"));
    assert_eq!(normalize_input("127.0.0.1:8000/x").as_deref(), Some("http://127.0.0.1:8000/x"));
    assert_eq!(normalize_input("https://example.com/x").as_deref(), Some("https://example.com/x"));
    assert_eq!(normalize_input("http://example.com").as_deref(), Some("http://example.com/"));
    assert_eq!(normalize_input("mailto:a@b.c").as_deref(), Some("mailto:a@b.c"));
    assert_eq!(normalize_input("hello").as_deref(), None);
    assert_eq!(normalize_input("hello world").as_deref(), None);
    assert_eq!(normalize_input("").as_deref(), None);
}
```

Numbers the URL parser would read as IPv4 addresses, and names with empty
labels or misplaced hyphens, are not addresses. A full IPv4 address, a
bracketed IPv6 loopback with a port, and a name with a trailing dot are.
This fails if `looks_like_host` trusts the parsed host alone, or stops
checking the labels.

```rust
#[test]
fn numbers_and_malformed_names_are_not_addresses() {
    for input in ["42", "1234", "2130706433", "1.2.3", "a.", "..", "-.-", ".example.com", "-x.example", "x-.example", "a.-b.example"] {
        assert_eq!(normalize_input(input), None, "{input}");
    }
    assert_eq!(normalize_input("192.168.1.1").as_deref(), Some("http://192.168.1.1/"));
    assert_eq!(normalize_input("[::1]:3000").as_deref(), Some("http://[::1]:3000/"));
    assert_eq!(normalize_input("example.com.").as_deref(), Some("https://example.com./"));
}
```

A local-network address typed without a scheme gets `http://`, as other
browsers do: the devices there (routers, printers, NAS boxes) usually serve
plain HTTP, and D9 allows plain HTTP to them. That covers a private IPv4
address, a single-label name given with a port, and a name with a local
suffix. (A single word typed alone, such as `hello`, is still not an
address.) This fails if local addresses get `https://`, which those devices
mostly don't serve.

```rust
#[test]
fn local_network_input_gets_http() {
    let mut wrong = Vec::new();
    for (input, want) in [
        ("192.168.77.1:8080/typed", "http://192.168.77.1:8080/typed"),
        ("10.0.0.5", "http://10.0.0.5/"),
        ("nas:8080/typed", "http://nas:8080/typed"),
        ("printer.local:8080/typed", "http://printer.local:8080/typed"),
        ("router.lan", "http://router.lan/"),
        ("box.home.arpa/admin", "http://box.home.arpa/admin"),
    ] {
        let got = normalize_input(input);
        if got.as_deref() != Some(want) {
            wrong.push(format!("{input} -> {got:?}, want {want}"));
        }
    }
    assert!(wrong.is_empty(), "{wrong:#?}");
}
```

A public name or address typed without a scheme still gets `https://`. This
fails if public addresses get `http://`, which the policy would refuse.

```rust
#[test]
fn public_input_without_a_scheme_gets_https() {
    for (input, want) in [
        ("example.com", "https://example.com/"),
        ("public.test:8443/typed", "https://public.test:8443/typed"),
        ("8.8.8.8", "https://8.8.8.8/"),
    ] {
        assert_eq!(normalize_input(input).as_deref(), Some(want), "{input}");
    }
}
```

Typed credentials are kept, so the policy can refuse them with its own
reason. This fails if `has_scheme` reads `user:` as a scheme, or the
credentials are dropped.

```rust
#[test]
fn credentials_in_input_are_kept_for_the_policy_to_refuse() {
    assert_eq!(normalize_input("user:pass@example.com").as_deref(), Some("https://user:pass@example.com/"));
}
```

Credentials may hold an `@` themselves, so the host is what follows the
last `@` in the typed authority. Here the host is an IPv4 address, which is
an address only when typed as four numbers, so reading it from after the
first `@` (`home:pw@1.2.3.4`, cut at its colon to `home`) would judge the
wrong text. The input is a URL refused for its credentials. This fails if
`typed_host` looks for the first `@` instead of the last.

```rust
#[test]
fn credentials_holding_an_at_end_at_the_last_at() {
    let ip = Host::Ipv4(std::net::Ipv4Addr::new(1, 2, 3, 4));
    assert!(looks_like_host("me@home:pw@1.2.3.4", &ip), "the host is read after the last @");
    let got = normalize_input("me@home:pw@1.2.3.4");
    assert_eq!(host_of(got.as_deref().unwrap_or("")), "1.2.3.4", "{got:?}");
    assert_eq!(
        crate::viewer::check(got.as_deref().unwrap(), true),
        crate::viewer::Decision::Refuse(crate::viewer::Reason::Credentials)
    );
}
```

An `@` after the host, in the path, query or fragment, is part of the
address, not credentials: such text is an address of the site before the
`@`, with that path, and its host is never the text after the `@`. Each
case is checked twice: the URL as a whole, and the host the URL parser
reads from it (`host_of`), so a URL that kept the text but moved the host
can't pass.

```rust
fn host_of(url: &str) -> String {
    url::Url::parse(url).ok().and_then(|u| u.host_str().map(str::to_string)).unwrap_or_default()
}
```

`a.example/@evil.example` is the hostile form: what follows the `@` looks
like a host and must not become one. This fails if the `@` is searched for
past the typed authority.

```rust
#[test]
fn an_at_sign_after_the_host_is_part_of_the_address() {
    for (input, want, host) in [
        ("youtube.com/@channel", "https://youtube.com/@channel", "youtube.com"),
        ("medium.com/@writer/post", "https://medium.com/@writer/post", "medium.com"),
        ("https://example.com/a@b", "https://example.com/a@b", "example.com"),
        ("example.com/?q=a@b", "https://example.com/?q=a@b", "example.com"),
        ("example.com/a@b", "https://example.com/a@b", "example.com"),
        ("example.com#x@y", "https://example.com/#x@y", "example.com"),
        ("a.example/@evil.example", "https://a.example/@evil.example", "a.example"),
        ("a.example/x@evil.example/y", "https://a.example/x@evil.example/y", "a.example"),
        ("localhost:3000/@me", "http://localhost:3000/@me", "localhost"),
    ] {
        let got = normalize_input(input);
        assert_eq!(got.as_deref(), Some(want), "{input}");
        assert_eq!(host_of(got.as_deref().unwrap_or("")), host, "host of {input}");
    }
}
```

A typed scheme and typed credentials still work as before alongside such a
path, and the policy still refuses the result for its credentials. This
fails if the fix for an `@` in the path stops credentials being read as
credentials.

```rust
#[test]
fn credentials_before_the_host_are_still_credentials_beside_an_at_in_the_path() {
    let got = normalize_input("user:pass@example.com/@channel");
    assert_eq!(got.as_deref(), Some("https://user:pass@example.com/@channel"));
    let parsed = url::Url::parse(got.as_deref().unwrap()).unwrap();
    assert_eq!((parsed.username(), parsed.password(), parsed.host_str()), ("user", Some("pass"), Some("example.com")));
    // And the policy still refuses it for its credentials.
    assert_eq!(
        crate::viewer::check(got.as_deref().unwrap(), true),
        crate::viewer::Decision::Refuse(crate::viewer::Reason::Credentials)
    );
}
```

The control: a single word before the `/` is still not an address, so the
cases above pass only because the host before the `@` is read. This fails if
an `@` in the path makes any text an address.

```rust
#[test]
fn a_single_word_before_an_at_path_is_still_not_an_address() {
    for input in ["hello/@channel", "hello/?q=a@b.example", "hello#a@b.example"] {
        assert_eq!(normalize_input(input), None, "{input}");
    }
}
```

A backslash before an `@` is read as the URL parser and the engine read it,
as a `/`: `hello\@evil.example` is `hello/@evil.example`, and
`a.example\@evil.example` is `a.example/@evil.example`. So the host is the
text before the `\`, and the text after the `@` is only a path. Each is
checked against its `/` form, which the tests above pin. The `/` forms are
also checked to differ from each other (one is an address, one isn't), so
the comparison isn't between two results that are always the same.
`a.example\@1.2.3` is the case where taking the host from after the `@`
would refuse an address the `/` form accepts. This fails if
`typed_authority` stops ending at a `\`.

```rust
#[test]
fn a_backslash_before_an_at_is_read_as_a_slash() {
    // Control: the forms compared give different results, and the
    // hostile one is pinned above.
    assert_eq!(normalize_input("hello/@evil.example"), None, "control");
    assert_eq!(
        normalize_input("a.example/@evil.example").as_deref(),
        Some("https://a.example/@evil.example"),
        "control"
    );
    let differ: Vec<_> = [
        ("hello\\@evil.example", "hello/@evil.example"),
        ("a.example\\@evil.example", "a.example/@evil.example"),
        ("a.example\\@1.2.3", "a.example/@1.2.3"),
    ]
    .into_iter()
    .map(|(backslash, slash)| (backslash, normalize_input(backslash), normalize_input(slash)))
    .filter(|(_, b, s)| b != s)
    .collect();
    assert!(differ.is_empty(), "read differently from the / form (input, got, / form gives): {differ:?}");
}
```

### Searching from the address field (D215)

`search_or_address` trims, then follows the rule: a space, or no dot and
no scheme, is a search; `localhost`, an IP address and a scheme stay
addresses. `user_address` turns a search into a Brave Search URL with the
text percent-encoded, and leaves a real address to the checks it already
had. Empty text is refused as before. This fails if a space is kept as
an address, a host with a dot is searched, or `+` and `?` are left raw
in the query.

```rust
#[test]
fn text_with_a_space_or_no_dot_and_no_scheme_is_a_search() {
    let brave = |query: &str| format!("https://search.brave.com/search?q={query}");
    let searches = [
        ("foo bar.com", "foo bar.com", "foo%20bar.com"),
        ("  foo bar.com  ", "foo bar.com", "foo%20bar.com"),
        ("example", "example", "example"),
        ("  example  ", "example", "example"),
        ("what is 2+2?", "what is 2+2?", "what%20is%202%2B2%3F"),
        ("  what is 2+2?  ", "what is 2+2?", "what%20is%202%2B2%3F"),
        ("café", "café", "caf%C3%A9"),
        ("東京", "東京", "%E6%9D%B1%E4%BA%AC"),
        ("nas:8080", "nas:8080", "nas%3A8080"),
        ("chapter:12", "chapter:12", "chapter%3A12"),
        ("john:316", "john:316", "john%3A316"),
        ("error:404", "error:404", "error%3A404"),
    ];
    for (input, trimmed, query) in searches {
        assert_eq!(search_or_address(input), Typed::Search(trimmed.into()), "{input}");
        assert_eq!(user_address(input, false, false), Ok(brave(query)), "{input}");
    }
    let addresses = [
        "example.com",
        "  example.com  ",
        "localhost",
        "localhost:8080",
        "127.0.0.1",
        "[::1]:3000",
        "http://x",
        "file:///tmp",
        "about:blank",
    ];
    for input in addresses {
        assert_eq!(search_or_address(input), Typed::Address(input.trim().into()), "{input}");
        assert_eq!(user_address(input, true, false), address_only(input, true), "{input} stays on the address checks");
    }
    assert_eq!(user_address("example.com", false, false).as_deref(), Ok("https://example.com/"));
    assert_eq!(user_address("  example.com  ", false, false).as_deref(), Ok("https://example.com/"));
    assert_eq!(user_address("localhost", false, false).as_deref(), Ok("http://localhost/"));
    assert_eq!(user_address("localhost:8080", false, false).as_deref(), Ok("http://localhost:8080/"));
    assert_eq!(user_address("127.0.0.1", false, false).as_deref(), Ok("http://127.0.0.1/"));
    assert_eq!(user_address("[::1]:3000", false, false).as_deref(), Ok("http://[::1]:3000/"));
    assert_eq!(user_address("about:blank", false, false).as_deref(), Ok("about:blank"));
    assert_eq!(user_address("http://x", false, false).as_deref(), Ok("http://x/"));
    assert_eq!(user_address("file:///tmp", true, false).ok().as_deref(), normalize_input("file:///tmp").as_deref());
    assert_eq!(search_or_address(""), Typed::Address(String::new()));
    assert_eq!(search_or_address("   "), Typed::Address(String::new()));
    assert_eq!(user_address("", false, false), Err(Refused::NotAnAddress));
    assert_eq!(user_address("   ", false, false), Err(Refused::NotAnAddress));
}
```

Text with a space and no password is a search, always (the Human, 2026-12-01): a word and
a colon before a space is the start of a sentence, whatever the word, so
`TypeError: x is undefined`, `note: buy milk`, `HTTP: the definitive
guide`, `About: me`, `javascript: tutorial` and `mailto: x` are searches,
and none is refused. So is `nas:8080 admin`, a name and port with a word
after it. A real address with a scheme or a port, and no
space, still opens as one, and `javascript:` typed with no space is still
refused. This fails if a scheme followed by a space keeps text from being
searched, or if a typed `javascript:` address with no space is searched.

```rust
#[test]
fn text_with_a_space_is_a_search_whatever_it_starts_with() {
    let brave = |query: &str| format!("https://search.brave.com/search?q={query}");
    for (input, query) in [
        ("TypeError: x is undefined", "TypeError%3A%20x%20is%20undefined"),
        ("note: buy milk", "note%3A%20buy%20milk"),
        ("re: meeting notes", "re%3A%20meeting%20notes"),
        ("  Re: meeting notes  ", "Re%3A%20meeting%20notes"),
        ("HTTP: the definitive guide", "HTTP%3A%20the%20definitive%20guide"),
        ("About: me", "About%3A%20me"),
        ("javascript: tutorial", "javascript%3A%20tutorial"),
        ("mailto: x", "mailto%3A%20x"),
        ("JavaScript: alert(1)", "JavaScript%3A%20alert%281%29"),
        ("data:text/plain,two words", "data%3Atext%2Fplain%2Ctwo%20words"),
        ("HTTP://a b", "HTTP%3A%2F%2Fa%20b"),
        ("nas:8080 admin", "nas%3A8080%20admin"),
    ] {
        assert_eq!(search_or_address(input), Typed::Search(input.trim().into()), "{input}");
        assert_eq!(user_address(input, false, false), Ok(brave(query)), "{input}");
    }
    for (input, opens) in [
        ("http://x", "http://x/"),
        ("about:blank", "about:blank"),
        ("mailto:a@b.c", "mailto:a@b.c"),
        ("data:text/plain,hi", "data:text/plain,hi"),
        ("file:///tmp/a.txt", "file:///tmp/a.txt"),
        ("localhost:8080", "http://localhost:8080/"),
        ("example.com:8080/path", "https://example.com:8080/path"),
    ] {
        assert_eq!(search_or_address(input), Typed::Address(input.into()), "{input}");
        assert_eq!(user_address(input, true, false).as_deref(), Ok(opens), "{input}");
    }
    for input in ["javascript:alert(1)", "JavaScript:alert(1)", "javascript:"] {
        assert_eq!(search_or_address(input), Typed::Address(input.into()), "{input}");
        assert_eq!(user_address(input, false, false), Err(Refused::Policy(crate::viewer::Reason::Script)), "{input}");
    }
    assert_eq!(user_address("http://", false, false), Err(Refused::NotAnAddress), "a scheme with no host, no space");
}
```

Typed text with an `@` before its host is refused for credentials only
when it carries a password (the Human, 2026-12-01): `user:pass@host`,
`user:pass@nas:8080`, `a@b:c@host` and `https://user:pass@x` are
addresses the policy refuses (D20), and no Brave URL is made from them.
With a user name alone, or nothing before the `@`, text with no scheme
is a search: `bob@nas`, `foo@bar`, `someone@example.com`, `@name`. An `@`
in the path (`youtube.com/@channel`) is no credential. A typed URL with a
scheme and a user name but no password (`https://bob@example.com`) is
unchanged: an address, which the policy refuses for its user name. This
fails if a password is searched, or a user name alone with no scheme is
refused.

```rust
#[test]
fn typed_text_is_refused_for_credentials_only_with_a_password() {
    let brave = |query: &str| format!("https://search.brave.com/search?q={query}");
    for input in ["user:pass@host", "user:pass@nas:8080", "  user:pass@host  ", "a@b:c@host", "https://user:pass@x"] {
        assert_eq!(search_or_address(input), Typed::Address(input.trim().into()), "{input}");
        assert_eq!(
            user_address(input, false, false),
            Err(Refused::Policy(crate::viewer::Reason::Credentials)),
            "{input} is refused for its credentials"
        );
    }
    for (input, query) in [
        ("bob@nas", "bob%40nas"),
        ("foo@bar", "foo%40bar"),
        ("someone@example.com", "someone%40example.com"),
        ("@name", "%40name"),
        ("bob@nas:8080/admin", "bob%40nas%3A8080%2Fadmin"),
        ("user:@host", "user%3A%40host"),
    ] {
        assert_eq!(search_or_address(input), Typed::Search(input.into()), "{input}");
        assert_eq!(user_address(input, false, false), Ok(brave(query)), "{input}");
    }
    assert_eq!(user_address("youtube.com/@channel", false, false).as_deref(), Ok("https://youtube.com/@channel"));
    assert_eq!(search_or_address("https://bob@example.com"), Typed::Address("https://bob@example.com".into()));
    assert_eq!(
        user_address("https://bob@example.com", false, false),
        Err(Refused::Policy(crate::viewer::Reason::Credentials)),
        "a scheme and a user name: as before, refused for the user name"
    );
}
```

A password is never searched, space or not (the Human, 2026-12-01, R5
over R4): text with `name:password@` before a host in any of its words is
refused for its credentials, with the policy's reason, and no Brave URL
is made from it. An empty password, a user name alone, or an `@` in a
path after the host is no password, so the text is a search as its space
says. This fails if a password reaches a Brave URL, or text with no
password is refused.

```rust
#[test]
fn a_password_is_refused_with_or_without_a_space() {
    let brave = |query: &str| format!("https://search.brave.com/search?q={query}");
    for input in [
        "https://user:pass@x y",
        "user:pass@host x",
        "admin:hunter2@router.local extra",
        "  user:pass@host x  ",
        "my login is user:pass@host",
        "HTTPS://user:pass@x y",
        "http://user:pass@ x",
        "a@b:c@host x",
    ] {
        assert_eq!(search_or_address(input), Typed::Address(input.trim().into()), "{input}");
        assert_eq!(
            user_address(input, false, false),
            Err(Refused::Policy(crate::viewer::Reason::Credentials)),
            "{input} is refused for its credentials"
        );
    }
    for (input, query) in [
        ("user:@host x", "user%3A%40host%20x"),
        ("bob@nas x", "bob%40nas%20x"),
        ("example.com/a:b@c d", "example.com%2Fa%3Ab%40c%20d"),
        ("https://bob@x y", "https%3A%2F%2Fbob%40x%20y"),
    ] {
        assert_eq!(search_or_address(input), Typed::Search(input.into()), "{input}");
        assert_eq!(user_address(input, false, false), Ok(brave(query)), "{input}");
    }
}
```

A password typed before a host is a member of the trust switch (the
Human, 2026-12-04): `user_address`'s `passwords` is its form now. Safer,
the address is refused for its credentials, as above; looser, it is
given back with its password, for main to split the sign-in from
(`split_sign_in`), while the policy still refuses it for anything else
(plain HTTP to a public host). In either form text with a space that
holds a password is refused, a user name with no password and a scheme
is refused, and one with no scheme is searched. The setting is tied to
the rule through `TrustLinks::looser`: following the switch, the
password opens only while trusted; fixed, it opens always or never,
whatever the switch. `password_would_open` is true only for what the
looser form would open with a sign-in. This fails if the looser form
refuses a password, the safer form opens one, a space or a lone user name
opens in either, or a fixed setting follows the switch.

```rust
#[test]
fn a_password_before_the_host_opens_only_in_the_looser_form() {
    let refused = Err(Refused::Policy(crate::viewer::Reason::Credentials));
    for (input, opens) in [
        ("user:pass@example.com", "https://user:pass@example.com/"),
        ("http://ub-user:ub-pass@127.0.0.1:8080/auth", "http://ub-user:ub-pass@127.0.0.1:8080/auth"),
        ("admin:hunter2@router.local", "http://admin:hunter2@router.local/"),
        ("https://user:p%40ss@x.example/a", "https://user:p%40ss@x.example/a"),
    ] {
        assert_eq!(user_address(input, false, false), refused, "{input}, safer");
        assert_eq!(user_address(input, false, true).as_deref(), Ok(opens), "{input}, looser");
        assert!(password_would_open(input, false), "{input}");
    }
    assert_eq!(
        user_address("http://user:pass@example.com/", false, true),
        Err(Refused::Policy(crate::viewer::Reason::PlainHttp)),
        "looser, the policy still judges the rest"
    );
    assert!(!password_would_open("http://user:pass@example.com/", false));
    for input in ["user:pass@host x", "https://user:pass@x y", "my login is user:pass@host"] {
        for passwords in [false, true] {
            assert_eq!(user_address(input, false, passwords), refused, "{input}, looser {passwords}: never searched, never opened");
        }
        assert!(!password_would_open(input, false), "{input}");
    }
    for passwords in [false, true] {
        assert_eq!(user_address("https://bob@example.com", false, passwords), refused, "a user name alone, looser {passwords}");
        assert_eq!(
            user_address("bob@nas", false, passwords),
            Ok("https://search.brave.com/search?q=bob%40nas".to_string()),
            "no colon, no password: a search, looser {passwords}"
        );
    }
    assert!(!password_would_open("https://bob@example.com", false));
    assert_eq!(address_only("user:pass@example.com", false), refused, "a drop, a favorite, Home: always refused");

    let opens = |links: TrustLinks, trusted: bool| {
        user_address("user:pass@example.com", false, links.looser(Member::AddressPasswords, trusted)).is_ok()
    };
    let d = TrustLinks::default();
    assert!(!opens(d, false) && opens(d, true), "following the switch");
    let safer = d.with(Member::AddressPasswords, Link::Safer);
    assert!(!opens(safer, false) && !opens(safer, true), "fixed safer: never");
    let looser = d.with(Member::AddressPasswords, Link::Looser);
    assert!(opens(looser, false) && opens(looser, true), "fixed looser: always");
}
```

`split_sign_in` takes the name and password out of an address the field
opened, so the address loaded, shown and kept holds neither: the name
and password are decoded from the URL's percent-encoding, with the
origin they were typed for, which a request for a sign-in must match
(`answers`: scheme, host and port, a default port as its number, an
IPv6 host with or without brackets). An address with no password is
given back as it was, with no sign-in. This fails if the password stays
in the address, the name or password is still encoded, or another
origin is answered.

```rust
#[test]
fn the_sign_in_is_split_from_the_address() {
    let (url, sign_in) = split_sign_in("http://ub-user:ub-pass@127.0.0.1:8080/auth?x=1#f");
    assert_eq!(url, "http://127.0.0.1:8080/auth?x=1#f");
    let sign_in = sign_in.expect("a sign-in");
    assert_eq!((sign_in.name.as_str(), sign_in.password.as_str()), ("ub-user", "ub-pass"));
    assert!(sign_in.answers("http", "127.0.0.1", Some(8080)));
    assert!(!sign_in.answers("https", "127.0.0.1", Some(8080)), "another scheme");
    assert!(!sign_in.answers("http", "127.0.0.2", Some(8080)), "another host");
    assert!(!sign_in.answers("http", "127.0.0.1", Some(8081)), "another port");

    let (url, sign_in) = split_sign_in("https://a%40b:p%40ss%20w@Example.COM/");
    assert_eq!(url, "https://example.com/");
    let sign_in = sign_in.unwrap();
    assert_eq!((sign_in.name.as_str(), sign_in.password.as_str()), ("a@b", "p@ss w"));
    assert!(sign_in.answers("HTTPS", "EXAMPLE.com", Some(443)), "the default port, any case");

    let (url, sign_in) = split_sign_in("http://u:p@[::1]:3000/");
    assert_eq!(url, "http://[::1]:3000/");
    assert!(sign_in.unwrap().answers("http", "::1", Some(3000)), "IPv6 without its brackets");

    for plain in ["https://example.com/", "https://bob@example.com/", "about:blank", "not a url"] {
        assert_eq!(split_sign_in(plain), (plain.to_string(), None), "{plain}");
    }
}
```

The view's navigator holds the sign-in typed in the address for the
user's navigation it came with, and gives it to the first request for a
sign-in from its origin, once (`typed_sign_in`): a request from another
origin leaves it; a request after a failure takes it without answering,
so the box shows; the next commit, the user's stop, the page's process
ending and the next user navigation each end it. This fails if it
answers twice, answers a retry or another origin, or outlives its load.

```rust
#[test]
fn a_typed_sign_in_answers_its_origin_once() {
    let sign_in = || split_sign_in("http://u:p@127.0.0.1:8080/auth").1;
    let mut nav = ViewNavigator::default();
    nav.sign_in_typed(sign_in());
    assert_eq!(nav.typed_sign_in("http", "other.test", Some(8080), false), None, "another origin");
    let answer = nav.typed_sign_in("http", "127.0.0.1", Some(8080), false).expect("its origin");
    assert_eq!((answer.name.as_str(), answer.password.as_str()), ("u", "p"));
    assert_eq!(nav.typed_sign_in("http", "127.0.0.1", Some(8080), false), None, "once");

    nav.sign_in_typed(sign_in());
    assert_eq!(nav.typed_sign_in("http", "127.0.0.1", Some(8080), true), None, "a retry: the server refused it");
    assert_eq!(nav.typed_sign_in("http", "127.0.0.1", Some(8080), false), None, "and it is gone");

    let ends: [fn(&mut ViewNavigator); 4] = [
        |n| {
            n.commit("http://127.0.0.1:8080/auth");
        },
        ViewNavigator::cancel,
        ViewNavigator::ended,
        |n| n.sign_in_typed(None),
    ];
    for (i, end) in ends.into_iter().enumerate() {
        let mut nav = ViewNavigator::default();
        nav.sign_in_typed(sign_in());
        end(&mut nav);
        assert_eq!(nav.typed_sign_in("http", "127.0.0.1", Some(8080), false), None, "ending {i}");
    }
}
```

A sign-in typed for the scheme's default port answers a request there
however the port is given: the URL parser gives `http://host/` port 80
and `https://host/` port 443, while WebKitGTK reports a request on the
default port as 0, which `answer_typed` passes as none (found at review,
2026-12-04: the box showed for `http://user:pass@127.0.0.1/`). An
explicit default port typed is the same port. A port 0 typed is no
port, and answers nothing, whatever the engine reports. This fails if a
default port given as none or 0 isn't matched to the scheme's own, a
default is matched to another port, or a typed port 0 is taken for the
default.

```rust
#[test]
fn a_typed_sign_in_answers_its_default_port_however_it_is_given() {
    for (typed, scheme, port) in [
        ("http://u:p@127.0.0.1/auth", "http", 80),
        ("http://u:p@127.0.0.1:80/auth", "http", 80),
        ("https://u:p@example.com/", "https", 443),
        ("https://u:p@example.com:443/", "https", 443),
    ] {
        let sign_in = split_sign_in(typed).1.unwrap();
        let host = if scheme == "http" { "127.0.0.1" } else { "example.com" };
        for reported in [None, Some(0), Some(port)] {
            assert!(sign_in.answers(scheme, host, reported.filter(|p| *p != 0)), "{typed}: {reported:?}");
            assert!(sign_in.answers(scheme, host, reported), "{typed}: {reported:?} as given");
        }
        assert!(!sign_in.answers(scheme, host, Some(8080)), "{typed}: another port");
        assert!(!sign_in.answers(if scheme == "http" { "https" } else { "http" }, host, None), "{typed}: another scheme");
    }
    let on_8080 = split_sign_in("http://u:p@127.0.0.1:8080/").1.unwrap();
    assert!(!on_8080.answers("http", "127.0.0.1", None), "a port of its own isn't the default");
    let on_0 = split_sign_in("http://u:p@127.0.0.1:0/").1.unwrap();
    for reported in [None, Some(0), Some(80)] {
        assert!(!on_0.answers("http", "127.0.0.1", reported), "a typed port 0 answers nothing: {reported:?}");
    }
}
```

A typed sign-in's `Debug` shows where it is for and never the name or
password, so neither can reach a log or a panic message. This fails if
either is written.

```rust
#[test]
fn a_typed_sign_ins_debug_hides_the_name_and_password() {
    let sign_in = split_sign_in("https://someone:hunter2@example.com/").1.unwrap();
    let debug = format!("{sign_in:?}");
    assert!(debug.contains("example.com") && debug.contains("<hidden>"), "{debug}");
    assert!(!debug.contains("hunter2") && !debug.contains("someone"), "{debug}");
}
```

When a typed sign-in is sent, the view tells main at once, and the
notice (`SignInSent`) says only what is true then: that it was sent,
not that the site took it. It names the site as the address really names
it and the user name, never the password: a user name dressed as a site
reads "Sent your sign-in to evil.example as www.bank.com"; a port of the
site's own is named, a default one isn't; a control, bidi or
line-breaking character in the name (U+202E, U+2028, U+2029, a newline)
is written as its code, so it can't reorder or break the words. It is
acknowledge-only, with no condition, and the same sending again merges
into it. This fails if the password is shown, the site named is the one
the user name claims, a hidden or line-breaking character is shown as
itself, or the wording claims more than the sending.

```rust
#[test]
fn a_sent_typed_sign_in_is_told_with_its_real_site_and_never_its_password() {
    let notice = |typed: &str| {
        let sign_in = split_sign_in(typed).1.unwrap();
        NoticeKind::SignInSent { site: sign_in.site(), name: sign_in.name_shown() }
    };
    let kind = notice("https://www.bank.com:secret@evil.example/login");
    assert_eq!(kind.detail(), "Sent your sign-in to evil.example as www.bank.com");
    assert!(!kind.title().contains("secret") && !kind.detail().contains("secret"));
    assert!(!kind.title().contains("Signed in") && !kind.detail().contains("Signed in"), "sent, not accepted");
    assert!(kind.acknowledge_only() && !kind.has_condition());
    let mut n = Notices::default();
    let id = n.add(kind.clone(), "22:40".into()).unwrap();
    assert_eq!(n.add(kind, "22:41".into()), Some(id), "the same sending again merges");
    assert_eq!(n.get(id).unwrap().count, 2);

    assert_eq!(notice("http://admin:pw@127.0.0.1:8080/").detail(), "Sent your sign-in to 127.0.0.1:8080 as admin");
    assert_eq!(notice("http://admin:pw@[::1]/").detail(), "Sent your sign-in to [::1] as admin");
    assert_eq!(
        notice("https://moc.knab%E2%80%AE:pw@evil.example/").detail(),
        "Sent your sign-in to evil.example as moc.knab\\u{202e}"
    );
    assert_eq!(
        notice("https://a%E2%80%A8b%E2%80%A9c%0Ad:pw@evil.example/").detail(),
        "Sent your sign-in to evil.example as a\\u{2028}b\\u{2029}c\\u{a}d"
    );
}
```

A name with a port and a path is an address only when the name is one
`normalize_input` accepts, so a malformed name is searched rather than
classed as an address and refused: `-nas:8080/x`, `nas-:8080/x`. Text
holding a zero-width, bidi or other hidden character, or a control
character, never takes that route either, since the URL parser drops some
of them from the host. This fails if any of these is classed as an
address.

```rust
#[test]
fn a_malformed_or_hidden_name_with_a_port_and_a_path_is_a_search() {
    let brave = |query: &str| format!("https://search.brave.com/search?q={query}");
    for (input, query) in [
        ("-nas:8080/x", "-nas%3A8080%2Fx"),
        ("nas-:8080/x", "nas-%3A8080%2Fx"),
        ("nas\u{200B}:8080/x", "nas%E2%80%8B%3A8080%2Fx"),
        ("nas\u{200D}:8080/x", "nas%E2%80%8D%3A8080%2Fx"),
        ("nas\u{202E}:8080/x", "nas%E2%80%AE%3A8080%2Fx"),
        ("nas\u{2066}:8080/x", "nas%E2%81%A6%3A8080%2Fx"),
        ("nas\u{00AD}:8080/x", "nas%C2%AD%3A8080%2Fx"),
        ("nas\u{FEFF}:8080/x", "nas%EF%BB%BF%3A8080%2Fx"),
        ("nas:8080/\u{200B}x", "nas%3A8080%2F%E2%80%8Bx"),
    ] {
        assert_eq!(search_or_address(input), Typed::Search(input.into()), "{input:?}");
        assert_eq!(user_address(input, false, false), Ok(brave(query)), "{input:?}");
    }
    assert_eq!(user_address("nas:8080/x", false, false).as_deref(), Ok("http://nas:8080/x"), "the control: a plain name opens");
}
```

A single name typed with a port and a path is an address, and gets
`http://` as a local name (D78; the Human, 2026-12-01): `nas:8080/admin`
opens `http://nas:8080/admin`, as does `price:100/month`, which the
Human accepted. With a port and no path it is a search: `nas:8080`,
`chapter:12`, `error:404`. `localhost:8080` stays an address, and a name
typed with its scheme is one too. A word, a colon and a word (`foo:bar`)
has a scheme's form, so it stays an address, which the policy lets
through as any typed scheme it doesn't refuse (WebKit then opens it or
not). This fails if a name with a port and a path is searched, or a name
with a port alone is opened.

```rust
#[test]
fn a_name_with_a_port_and_a_path_is_an_address_and_with_a_port_alone_a_search() {
    for (input, opens) in [
        ("nas:8080/admin", "http://nas:8080/admin"),
        ("nas:8080/noscheme-lan-name", "http://nas:8080/noscheme-lan-name"),
        ("nas:8080/", "http://nas:8080/"),
        ("nas:8080\\admin", "http://nas:8080/admin"),
        ("price:100/month", "http://price:100/month"),
        ("localhost:8080", "http://localhost:8080/"),
        ("localhost:8080/x", "http://localhost:8080/x"),
    ] {
        assert_eq!(search_or_address(input), Typed::Address(input.into()), "{input}");
        assert_eq!(user_address(input, false, false).as_deref(), Ok(opens), "{input}");
    }
    for input in ["nas:8080", "chapter:12", "error:404", "nas/admin", "nas:8080?x=1"] {
        assert_eq!(search_or_address(input), Typed::Search(input.into()), "{input}");
    }
    assert_eq!(user_address("http://nas:8080", false, false).as_deref(), Ok("http://nas:8080/"), "with its scheme, an address");
    assert_eq!(search_or_address("nas:8080/admin x"), Typed::Search("nas:8080/admin x".into()), "a space still searches");
    assert_eq!(search_or_address("foo:bar"), Typed::Address("foo:bar".into()));
    assert_eq!(user_address("foo:bar", false, false).as_deref(), Ok("foo:bar"));
}
```

A drop, a favorite and a history item are addresses only (`address_only`):
the same text the address field would search is refused, and a real
address is the one `user_address` would open. This fails if a saved item
or a drop becomes a search.

```rust
#[test]
fn a_drop_a_favorite_and_a_history_item_stay_addresses() {
    for input in ["foo bar.com", "example", "what is 2+2?", "café", "東京", "", "   "] {
        assert_eq!(address_only(input, false), Err(Refused::NotAnAddress), "{input}");
    }
    assert_eq!(address_only("nas:8080", false).as_deref(), Ok("http://nas:8080/"));
    assert_ne!(user_address("nas:8080", false, false).as_deref(), address_only("nas:8080", false).as_deref());
    for input in ["example.com", "  example.com  ", "localhost", "localhost:8080", "127.0.0.1", "[::1]:3000", "about:blank", "http://x"] {
        assert_eq!(address_only(input, false), user_address(input, false, false), "{input}");
        assert!(address_only(input, false).is_ok(), "{input}");
    }
    assert_eq!(address_only("javascript:alert(1)", false), user_address("javascript:alert(1)", false, false));
}
```

### What the address field suggests (D216)

`suggest` ranks history, favorites and open lanes. These helpers build
the three from the pages a test names: an address, a title and, for a
visit, its time.

```rust
fn history_of(visits: &[(&str, &str, u64)]) -> History {
    History {
        dir: std::path::PathBuf::new(),
        recording: true,
        visits: visits
            .iter()
            .map(|(url, title, at)| Visit {
                url: (*url).to_string(),
                title: (!title.is_empty()).then(|| (*title).to_string()),
                at: *at,
            })
            .collect(),
        generation: 0,
        waiting: std::collections::HashMap::new(),
        failure_reported: false,
    }
}

fn favorites_of(pages: &[(&str, &str)]) -> Favorites {
    let mut favorites = Favorites::default();
    for (url, title) in pages {
        assert!(favorites.add(url, title), "{url}");
    }
    favorites
}

fn lanes_of(pages: &[(&str, &str)]) -> Navigator {
    let pages = pages
        .iter()
        .enumerate()
        .map(|(i, (url, title))| Page {
            id: format!("p{i}"),
            title: (*title).to_string(),
            url: (*url).to_string(),
            kind: Kind::Page,
            zoom: None,
        })
        .collect();
    Navigator::from_rows(vec![row_with("r0", pages)])
}

fn page_urls(items: &[Suggestion]) -> Vec<&str> {
    items
        .iter()
        .filter_map(|item| match item {
            Suggestion::Page { url, .. } => Some(url.as_str()),
            Suggestion::Search(_) => None,
        })
        .collect()
}
```

An address prefix beats a title that only starts with the query, even
when that title was visited later and is a favorite. The match ignores
case. The query is a search, so Brave is last. This fails if the title
outranks the address, or the search row leads.

```rust
#[test]
fn an_address_prefix_beats_a_title_word_start() {
    let history = history_of(&[
        ("https://example.com/", "Notes", 1),
        ("https://other.example/notes", "Example", 100),
    ]);
    let favorites = favorites_of(&[("https://other.example/notes", "Example")]);
    let got = suggest("example", &history, &favorites, &Navigator::new(), 8);
    assert_eq!(page_urls(&got), ["https://example.com/", "https://other.example/notes"]);
    assert_eq!(got.last().map(Suggestion::line).as_deref(), Some("Search Brave for \"example\""));
    let upper = suggest("EXAMPLE", &history, &favorites, &Navigator::new(), 8);
    assert_eq!(page_urls(&upper), page_urls(&got));
}
```

A title word-start beats a substring of a title or of an address, even
when the substring was visited later. This fails if a match in the
middle of a word outranks a word that starts with the query.

```rust
#[test]
fn a_title_word_start_beats_a_substring() {
    let history = history_of(&[
        ("https://other.example/item", "Handbook", 100),
        ("https://other.example/booked", "Other", 200),
        ("https://other.example/shop", "Bookshop", 1),
    ]);
    let got = suggest("book", &history, &Favorites::default(), &Navigator::new(), 8);
    assert_eq!(page_urls(&got), ["https://other.example/shop", "https://other.example/booked", "https://other.example/item"]);
    assert_eq!(got[0], Suggestion::Page { url: "https://other.example/shop".into(), title: "Bookshop".into() });
}
```

The more recent visit wins when the fit is the same, and it wins over a
favorite that was visited earlier. This fails if a favorite or an older
visit leads.

```rust
#[test]
fn a_more_recent_visit_leads_when_the_fit_ties() {
    let history = history_of(&[
        ("https://news.example/old", "Old", 1),
        ("https://news.example/new", "New", 50),
    ]);
    let favorites = favorites_of(&[("https://news.example/old", "Old")]);
    let got = suggest("news", &history, &favorites, &Navigator::new(), 8);
    assert_eq!(page_urls(&got), ["https://news.example/new", "https://news.example/old"]);
}
```

At the same visit time, a favorite comes before history. This fails if
the history row leads when the visits are equally recent.

```rust
#[test]
fn a_favorite_leads_when_the_visit_is_as_recent() {
    let history = history_of(&[
        ("https://news.example/hist", "Hist", 10),
        ("https://news.example/fav", "Fav", 10),
    ]);
    let favorites = favorites_of(&[("https://news.example/fav", "Fav")]);
    let got = suggest("news", &history, &favorites, &Navigator::new(), 8);
    assert_eq!(page_urls(&got), ["https://news.example/fav", "https://news.example/hist"]);
}
```

The same address is one row, whether it is in the history twice, a
favorite and an open lane, and a fragment does not make another row. The
title is the most recent visit's. An open lane that is nowhere else is
still suggested. This fails if one address is listed twice, or an open
page is skipped.

```rust
#[test]
fn the_same_address_is_listed_once() {
    let history = history_of(&[("https://example.com/", "Old", 1), ("https://example.com/#mid", "From history", 3)]);
    let favorites = favorites_of(&[("https://example.com/#z", "Starred")]);
    let lanes = lanes_of(&[("https://example.com/", "Open tab"), ("https://recipes.example/cook", "Recipes")]);
    let got = suggest("example", &history, &favorites, &lanes, 8);
    assert_eq!(page_urls(&got), ["https://example.com/", "https://recipes.example/cook"]);
    assert_eq!(got[0], Suggestion::Page { url: "https://example.com/".into(), title: "From history".into() });
    assert_eq!(got.iter().filter(|item| matches!(item, Suggestion::Page { url, .. } if url == "https://example.com/")).count(), 1);
}
```

The list stops at `limit`, and the search row is last and counts. A
complete address has no search row, so the limit is all pages. Empty
text and a limit of zero suggest nothing. This fails if the search row
is dropped, leads, or is extra past the limit.

```rust
#[test]
fn suggestions_stop_at_the_limit_and_the_search_is_last() {
    let history = history_of(&[
        ("https://news.example/a", "A", 4),
        ("https://news.example/b", "B", 3),
        ("https://news.example/c", "C", 2),
        ("https://news.example/d", "D", 1),
    ]);
    let none = Favorites::default();
    let lanes = Navigator::new();
    let got = suggest("news", &history, &none, &lanes, 3);
    assert_eq!(got.len(), 3);
    assert_eq!(page_urls(&got), ["https://news.example/a", "https://news.example/b"]);
    assert_eq!(got[2].line(), "Search Brave for \"news\"");
    let whole = suggest("news.example", &history, &none, &lanes, 2);
    assert_eq!(page_urls(&whole), ["https://news.example/a", "https://news.example/b"]);
    assert!(whole.iter().all(|item| !matches!(item, Suggestion::Search(_))));
    assert!(suggest("  ", &history, &none, &lanes, 8).is_empty());
    assert!(suggest("news", &history, &none, &lanes, 0).is_empty());
    let only = suggest("zzzz", &history, &none, &lanes, 5);
    assert_eq!(only.len(), 1);
    assert_eq!(only[0].line(), "Search Brave for \"zzzz\"");
}
```

A new document's page (W5) is an open lane's page whose address opens
nothing, so it is never suggested, though its title matches; a file's
Markdown page beside it is. This fails if typing "Untitled" offers an
address that leads nowhere.

```rust
#[test]
fn a_new_document_is_never_suggested() {
    let mut lanes = Navigator::from_items(vec![loose(row_with("r1", vec![md("e1", "mako-new:1"), md("e2", "file:///n/Untitled.md")]))]);
    assert!(lanes.set_title("e1", "Untitled") && lanes.set_title("e2", "Untitled.md"));
    let got = suggest("Untitled", &history_of(&[]), &Favorites::default(), &lanes, 8);
    assert_eq!(page_urls(&got), ["file:///n/Untitled.md"]);
}
```

The inline completion (D216) is the rest of the best page's address,
without its scheme, when that address starts with the typed text. The
typed letters keep their case and the remainder keeps the address's.
A search row adds nothing, and neither does an exact match.

```rust
#[test]
fn the_best_page_is_completed_inline() {
    let page = Suggestion::Page { url: "https://example.com/a".into(), title: "Example".into() };
    let search = Suggestion::Search("example".into());
    assert_eq!(inline_completion("example", std::slice::from_ref(&page)).as_deref(), Some(".com/a"));
    assert_eq!(inline_completion("EXAMPLE", std::slice::from_ref(&page)).as_deref(), Some(".com/a"));
    assert_eq!(inline_completion("https://example.com", std::slice::from_ref(&page)), None, "the scheme is not what was typed");
    assert_eq!(inline_completion("example.com/a", std::slice::from_ref(&page)), None, "nothing past an exact match");
    assert_eq!(inline_completion("other", std::slice::from_ref(&page)), None);
    assert_eq!(inline_completion("example", std::slice::from_ref(&search)), None, "a search row is never completed");
    assert_eq!(inline_completion("example", &[search, page]), None, "only the best row");
    assert_eq!(inline_completion("", &[]), None);
    let mixed = Suggestion::Page { url: "http://Example.com/Path".into(), title: String::new() };
    assert_eq!(inline_completion("example", &[mixed]).as_deref(), Some(".com/Path"));
}
```

The list sits under the address field (D216), only while it has rows.
↑↓ moves the highlight and marks it moved, including a single row, and
the completion stays the best row's. Closing it, or opening another
panel, takes its place away.

```rust
#[test]
fn the_suggestion_list_sits_under_the_field_and_moves() {
    assert!(suggest_panel(MIN_WIDTH).height <= MIN_HEIGHT - BAR_HEIGHT, "it fits below the bar");
    let wide = suggest_panel(1200);
    assert_eq!(wide, Rect { x: FIELD_X, y: BAR_HEIGHT, width: 1200 - FIELD_X - FIELD_RIGHT, height: SUGGEST_HEIGHT });
    assert_eq!(suggest_panel(10).width, MIN_WIDTH - FIELD_X - FIELD_RIGHT);
    let alpha = Suggestion::Page { url: "http://localhost:8080/suggest-alpha".into(), title: "Alpha".into() };
    let beta = Suggestion::Page { url: "http://localhost:8080/suggest-beta".into(), title: "Beta".into() };
    let mut ui = Ui::new(Navigator::new(), String::new());
    assert_eq!(ui.layout(1200, 800).suggest, None);
    assert!(ui.set_suggest("localhost:8080/suggest", vec![alpha.clone(), beta.clone()], "-alpha".into()));
    assert_eq!(ui.layout(1200, 800).suggest, Some(wide));
    let field = ui.suggest_field().expect("open");
    assert_eq!(field.suffix, "-alpha");
    assert!(!field.moved);
    assert!(ui.suggest_list().rows[0].selected);
    assert!(!ui.suggest_list().rows[1].selected);
    assert!(ui.moved_suggestion().is_none(), "Return has not moved yet");
    assert!(ui.move_suggest(1));
    assert_eq!(ui.moved_suggestion(), Some(beta.clone()));
    assert_eq!(ui.suggest_field().expect("still open").suffix, "-alpha", "the completion stays the best row");
    assert!(ui.suggest_list().rows[1].selected);
    assert!(ui.move_suggest(-1));
    assert_eq!(ui.moved_suggestion(), Some(alpha), "back at the top, still moved");
    assert!(ui.close_suggest());
    assert_eq!(ui.layout(1200, 800).suggest, None);
    assert!(!ui.close_suggest());
    assert!(ui.set_suggest("two words", vec![Suggestion::Search("two words".into())], String::new()));
    assert!(ui.move_suggest(1), "the only row still counts as moved");
    assert!(matches!(ui.moved_suggestion(), Some(Suggestion::Search(_))));
    assert!(ui.open_popup(Popup::Menu));
    assert!(!ui.suggest_open(), "another panel closes the list");
    assert!(ui.set_suggest("two words", vec![Suggestion::Search("two words".into())], String::new()));
    assert!(ui.close_panels());
    assert!(!ui.suggest_open());
    assert_eq!(ui.suggest_at(3), None);
}
```

Return after ↑↓ (`suggest-open`) opens the moved row only when the list
is for the typed text it names (`chosen_suggestion`). The bar sends a
quick ↓ before Rust has answered its last `suggest`, and Rust takes the
`suggest` first, so the move lands on the new list and its row opens.
With no row moved, with the list closed (text past `MAX_URL`), or with a
list for other text, there is no row, and main makes it Return on the
typed text, as `navigate`: a stale row is never opened and the text is
never dropped. This fails if `suggest-open` opens the moved row of any
list, or opens nothing when there is none.

```rust
#[test]
fn return_after_the_arrows_opens_the_moved_row_of_the_typed_texts_list() {
    let history = history_of(&[("https://example.com/a", "", 1), ("https://example.com/b", "", 2)]);
    let mut ui = Ui::new(Navigator::new(), String::new());
    // A quick ↓: `suggest` for the new text, then the move, then Return.
    ui.type_suggest("exam", &history);
    ui.type_suggest("examp", &history);
    assert!(ui.move_suggest(1));
    let row = ui.chosen_suggestion("examp").expect("the moved row of the new list");
    assert_eq!(Some(row), ui.suggest_at(1));
    assert_eq!(ui.chosen_suggestion("exam"), None, "another text's list is not opened");
    // Typed again with no move: Return on the text.
    ui.type_suggest("exampl", &history);
    assert_eq!(ui.chosen_suggestion("exampl"), None, "no row moved");
    // Closed by text too long to be an address, then ↓ and Return.
    assert!(ui.move_suggest(1));
    let over = "a".repeat(MAX_URL + 1);
    let Some(ChromeMessage::Suggest { input }) = parse(&format!(r#"{{"type":"suggest","input":"{over}"}}"#)) else {
        panic!("kept")
    };
    ui.type_suggest(&input, &history);
    assert!(!ui.move_suggest(1));
    assert_eq!(ui.chosen_suggestion(&over), None, "the list closed: Return on the text");
    assert_eq!(ui.chosen_suggestion(""), None);
}
```

Return on the inline completion (D216) opens the completed row's stored
address, scheme and all, as Safari and Chrome do. The field's text has
lost the scheme: read again as typed, a `file:` address with no dot is
a Brave search and an `http:` one becomes `https:`. The row is given
only while the field's text is the query and the completion held for
it, the arrows have not moved, and the best row is a page. This fails
if accepting re-reads the visible text (the review of W2 task 5), or
opens a row for text the user has typed past.

```rust
#[test]
fn accepting_the_inline_completion_opens_the_stored_address() {
    for (url, typed) in [("file:///tmp/notes", "tmp/no"), ("http://example.org/a", "example.o"), ("http://localhost:8080/x", "local")] {
        let page = Suggestion::Page { url: url.into(), title: String::new() };
        let rows = vec![page.clone(), Suggestion::Search(typed.into())];
        let suffix = inline_completion(typed, &rows).expect("completed");
        let shown = format!("{typed}{suffix}");
        let mut ui = Ui::new(Navigator::new(), String::new());
        ui.set_suggest(typed, rows, suffix.clone());
        assert_eq!(ui.completed_suggestion(&shown), Some(page.clone()), "{url}");
        assert_eq!(ui.completed_suggestion(typed), None, "{url}: the completion removed");
        assert_eq!(ui.completed_suggestion(&format!("{shown}x")), None, "{url}: typed past it");
        assert!(ui.move_suggest(1));
        assert_eq!(ui.completed_suggestion(&shown), None, "{url}: the arrows moved; that is suggest-open's");
    }
    assert!(user_address("tmp/notes", false, false).unwrap().starts_with("https://search.brave.com/"), "the visible text of a file: row is a search");
    assert_eq!(user_address("example.org/a", false, false).as_deref(), Ok("https://example.org/a"), "and of an http: row is https:");
    let mut ui = Ui::new(Navigator::new(), String::new());
    assert_eq!(ui.completed_suggestion("anything"), None, "no list");
    ui.set_suggest("two words", vec![Suggestion::Search("two words".into())], String::new());
    assert_eq!(ui.completed_suggestion("two words"), None, "a search row is never completed");
}
```

### Display

`split_address` runs `display` and first checks its invariant, that the three
parts rejoin to exactly the URL, so every display test below also fails if a
split changes, drops or reorders any text.

```rust
fn split_address(url: &str) -> (String, String, String) {
    let d = display(url);
    assert_eq!(format!("{}{}{}", d.before, d.domain, d.after), url, "parts rejoin");
    (d.before, d.domain, d.after)
}
```

The registrable domain is emphasized, including under a multi-part public
suffix (`co.uk`) and with no path. This fails if the emphasis is the whole
host, or the last two labels whatever the suffix.

```rust
#[test]
fn registrable_domain_is_emphasized() {
    assert_eq!(
        split_address("https://mail.example.com/inbox?x=1"),
        ("https://mail.".into(), "example.com".into(), "/inbox?x=1".into())
    );
    assert_eq!(
        split_address("https://www.bbc.co.uk/news"),
        ("https://www.".into(), "bbc.co.uk".into(), "/news".into())
    );
    assert_eq!(split_address("https://example.com"), ("https://".into(), "example.com".into(), "".into()));
}
```

A lookalike host shows the domain that actually controls it. This fails if
the emphasis is taken from the front of the host.

```rust
#[test]
fn lookalike_hosts_show_who_controls_them() {
    let (_, domain, _) = split_address("https://paypal.com.login.evil.example/secure");
    assert_eq!(domain, "evil.example");
}
```

A name before an `@`, and a username and password, stay de-emphasized. This
fails if `host_in_text` searches from the start of the authority, where it
would find `bank.example` first, or from the character before the last `@`,
where a one-letter name before it would be found for a one-letter host.

```rust
#[test]
fn a_name_before_an_at_sign_is_not_the_domain() {
    assert_eq!(
        split_address("https://bank.example@evil.example/login"),
        ("https://bank.example@".into(), "evil.example".into(), "/login".into())
    );
    assert_eq!(
        split_address("https://u:p@www.example.com:8443/"),
        ("https://u:p@www.".into(), "example.com".into(), ":8443/".into())
    );
    assert_eq!(split_address("http://a@a/"), ("http://a@".into(), "a".into(), "/".into()));
}
```

In a web address a `\` ends the authority as a `/` does, because the URL
parser reads it as one in the special schemes (`http`, `https`, `ws`,
`wss`, `ftp`, `file`). So in `https://b\@ab.example/` the host is `b`, and
`ab.example` is only text in the path: the emphasis falls on the `b` before
the `\`, never on the `b` inside `ab.example`. Each case first checks the
parser's host, so the test pins the parser's reading as well as ours. In a
scheme that isn't special a `\` is not a `/`, so there the `@` still ends
the credentials: the control that `\` is judged by the scheme. This fails
if `host_in_text` doesn't end the authority at a `\` in a special scheme
(B26), or ends it there in every scheme.

```rust
#[test]
fn a_backslash_ends_the_authority_in_a_web_address() {
    for (url, host, want) in [
        ("https://b\\@ab.example/", "b", ("https://", "b", "\\@ab.example/")),
        ("http://a.example\\@evil.example/x", "a.example", ("http://", "a.example", "\\@evil.example/x")),
        ("wss://b\\x@b.example/", "b", ("wss://", "b", "\\x@b.example/")),
    ] {
        assert_eq!(host_of(url), host, "the parser's host of {url}");
        let (before, domain, after) = split_address(url);
        assert_eq!((before.as_str(), domain.as_str(), after.as_str()), want, "{url}");
    }
    let control = "foo://b\\@ab.example/";
    assert_eq!(host_of(control), "ab.example", "control: the parser's host of {control}");
    assert_eq!(
        split_address(control),
        ("foo://b\\@".into(), "ab.example".into(), "/".into()),
        "control: {control}"
    );
}
```

A port stays outside the emphasis. This fails if the emphasis runs to the
end of the authority.

```rust
#[test]
fn ports_stay_outside_the_emphasis() {
    assert_eq!(
        split_address("https://app.example.com:8443/x"),
        ("https://app.".into(), "example.com".into(), ":8443/x".into())
    );
}
```

`localhost` and IP addresses are emphasized whole, an IPv6 address with its
brackets. This fails if they are given a registrable domain, or nothing.

```rust
#[test]
fn local_and_ip_hosts_are_emphasized_whole() {
    assert_eq!(
        split_address("http://localhost:5173/"),
        ("http://".into(), "localhost".into(), ":5173/".into())
    );
    assert_eq!(split_address("http://127.0.0.1:8000/a"), ("http://".into(), "127.0.0.1".into(), ":8000/a".into()));
    assert_eq!(split_address("http://[::1]:3000/"), ("http://".into(), "[::1]".into(), ":3000/".into()));
}
```

URLs with no host, and text that isn't a URL, are not emphasized at all.
This fails if `display` emphasizes something it couldn't find as a host.

```rust
#[test]
fn urls_without_hosts_are_not_emphasized() {
    assert_eq!(split_address("about:blank"), ("about:blank".into(), "".into(), "".into()));
    assert_eq!(split_address("not a url"), ("not a url".into(), "".into(), "".into()));
}
```

A trailing dot falls outside the emphasized domain, but a host that is only
a dot keeps it. This fails if `emphasized` keeps the dot, or loses the
domain because `psl` doesn't expect it, or drops a lone dot and emphasizes
nothing.

```rust
#[test]
fn trailing_dot_hosts_emphasize_the_domain() {
    assert_eq!(
        split_address("https://www.example.com./x"),
        ("https://www.".into(), "example.com".into(), "./x".into())
    );
    assert_eq!(split_address("http://./"), ("http://".into(), ".".into(), "/".into()));
}
```

The parser drops a tab or a line break anywhere in a URL, so the host's text
can start after one; the emphasis still lands on the host's own text. This
fails if `host_in_text` loses the host's offset within the authority.

```rust
#[test]
fn a_tab_before_the_host_stays_before_the_domain() {
    assert_eq!(
        split_address("https://\twww.example.com/"),
        ("https://\twww.".into(), "example.com".into(), "/".into())
    );
}
```

## The layout

These tests pin down the promises made in the layout section of `ui.md`: the
bar spans the top, the views never overlap and cover the window exactly, the
pane takes its fixed column only when open, sizes below the minimum are
clamped rather than producing an empty or underflowing view, and a row of
none, one or two pages is arranged in the area left.

### The bar and the content

With the pane closed, the window is just the bar and the content: the pane
has no rectangle at all (D14). At a few common sizes, the bar is the full
width at the top, and the content is the full width and the rest of the
height, starting where the bar ends, with no gap and no overlap. This fails
if either rectangle is off by a size or a position, or a closed pane keeps
any space.

```rust
#[test]
fn bar_spans_the_top_and_content_fills_the_rest() {
    for (w, h) in [(1200, 800), (1920, 1080), (800, 600)] {
        let l = arrange(w, h, false, Content::None);
        assert_eq!(l.bar, Rect { x: 0, y: 0, width: w, height: BAR_HEIGHT });
        assert_eq!(l.area, Rect { x: 0, y: BAR_HEIGHT, width: w, height: h - BAR_HEIGHT });
        assert_eq!(l.pane, None);
    }
}
```

### The pane

When open, the pane is a column of its fixed width on the left below the
bar, the content moves right by that width, and the bar still spans the
whole window above both. This fails if the content doesn't make room for
the pane, or the bar narrows.

```rust
#[test]
fn the_open_pane_sits_left_of_the_content() {
    let l = arrange(1200, 800, true, Content::None);
    assert_eq!(l.pane, Some(Rect { x: 0, y: BAR_HEIGHT, width: PANE_WIDTH, height: 800 - BAR_HEIGHT }));
    assert_eq!(l.area, Rect { x: PANE_WIDTH, y: BAR_HEIGHT, width: 1200 - PANE_WIDTH, height: 800 - BAR_HEIGHT });
    assert_eq!(l.bar.width, 1200);
}
```

### The minimum size

At the minimum width with the pane open, the page still gets a usable width
(at least 300 pixels, D198), and the pane and content together fill the width.
This is the test that fails if `PANE_WIDTH` grows too close to `MIN_WIDTH`.

```rust
#[test]
fn the_pane_leaves_room_at_the_minimum_width() {
    assert_eq!(MIN_WIDTH, 600, "D198");
    let l = arrange(MIN_WIDTH, MIN_HEIGHT, true, Content::None);
    assert!(l.area.width >= 300);
    assert_eq!(l.pane.unwrap().width + l.area.width, MIN_WIDTH);
}
```

A window of exactly the minimum size is laid out like any other: no clamping
shows. This fails if the clamp is off by one.

```rust
#[test]
fn the_minimum_size_lays_out_exactly() {
    let l = arrange(MIN_WIDTH, MIN_HEIGHT, false, Content::None);
    assert_eq!(l.bar, Rect { x: 0, y: 0, width: MIN_WIDTH, height: BAR_HEIGHT });
    assert_eq!(l.area, Rect { x: 0, y: BAR_HEIGHT, width: MIN_WIDTH, height: MIN_HEIGHT - BAR_HEIGHT });
}
```

Smaller windows, down to zero by zero, are laid out at the minimum, so the
content never gets a zero size and the subtractions never underflow. This
fails if the clamp is removed: the subtraction would then panic in a test
build.

```rust
#[test]
fn tiny_windows_are_clamped_to_the_minimum() {
    let l = arrange(10, 10, false, Content::None);
    assert_eq!(l.bar.width, MIN_WIDTH);
    assert_eq!(l.area.height, MIN_HEIGHT - BAR_HEIGHT);
    let l = arrange(0, 0, false, Content::None);
    assert!(l.area.height > 0 && l.area.width > 0);
}
```

### Arranging a row

The tests below pin down `arrange` and `edge_at` for a row of none, one or
two pages (D37, D54), the split's divider and its drag (D39, spike T3), and
the minimum page width. Rows of three are checked through `Ui::layout`
below ("The layout and the divider"). A few helpers first.

M5 part 2's T0b wrote these for a pair, as `left`, `divider` and `right`
and a split's `ratio`; with rows of three (D177) an arrangement's pages and
dividers are lists (`pages`, `dividers`) and a split is its dividers'
`edges`, and the tests read them so, checking what they checked before: a
pair's left page is `pages[0]`, its right page `pages[1]`, its divider
`dividers[0]`, and its ratio its one edge.

`split` arranges a split of two at `ratio`.

```rust
fn split(w: u32, h: u32, pane_open: bool, ratio: f64) -> Arrangement {
    arrange(w, h, pane_open, Content::Split { edges: vec![ratio] })
}
```

`ratio_at` is a drag of a pair's divider, as `Ui::drag_divider` makes it:
`edge_at` for divider 0 of a split of two. Its edge is the left page's
share, the ratio, and its neighbours are the area's ends whatever the
split, so the split given is any.

```rust
fn ratio_at(w: u32, pane_open: bool, x: f64) -> f64 {
    edge_at(w, pane_open, &[0.5], 0, x)
}
```

`available` is the width the two pages share: the area less the divider.

```rust
fn available(area: Rect) -> u32 {
    area.width - DIVIDER_WIDTH
}
```

`assert_tiles` checks that a split's left page, divider and right page
exactly tile its area, in that order from the left: each starts where the
one before ends, the last ends at the area's right edge, and all three have
the area's top and height. Their widths then sum to the area's, with no gap
and no overlap. A split of two has those three views and no others.

```rust
fn assert_tiles(a: &Arrangement) {
    assert_eq!((a.pages.len(), a.dividers.len()), (2, 1), "{a:?}");
    let (l, d, r) = (a.pages[0], a.dividers[0], a.pages[1]);
    let area = a.area;
    for v in [l, d, r] {
        assert_eq!((v.y, v.height), (area.y, area.height), "{a:?}");
    }
    assert_eq!(l.x, area.x, "{a:?}");
    assert_eq!(d.x, l.x + l.width, "{a:?}");
    assert_eq!(d.width, DIVIDER_WIDTH, "{a:?}");
    assert_eq!(r.x, d.x + d.width, "{a:?}");
    assert_eq!(r.x + r.width, area.x + area.width, "{a:?}");
}
```

`assert_minimums` checks the minimum page width. Where the area has room for
two minimum pages, each page gets at least the minimum. Where it hasn't, the
two pages split what there is equally, to within the odd pixel.

```rust
fn assert_minimums(a: &Arrangement) {
    let (l, r) = (a.pages[0].width, a.pages[1].width);
    if available(a.area) >= 2 * MIN_PAGE_WIDTH {
        assert!(l >= MIN_PAGE_WIDTH && r >= MIN_PAGE_WIDTH, "{a:?}");
    } else {
        assert!(l.abs_diff(r) <= 1, "{a:?}");
    }
}
```

`assert_share` checks that the left page has `ratio` of the available width,
clamped to the minimums, to within a pixel of rounding. It applies where the
area has room for two minimum pages.

```rust
fn assert_share(a: &Arrangement, ratio: f64) {
    let avail = available(a.area) as f64;
    let min = MIN_PAGE_WIDTH as f64;
    let want = (ratio * avail).clamp(min, avail - min);
    let got = a.pages[0].width as f64;
    assert!((got - want).abs() <= 1.0, "ratio {ratio}: left {got}, want {want}: {a:?}");
}
```

The ratios the sweeps try: the start, the ends, values past both ends, and a
few in between.

```rust
const RATIOS: [f64; 10] = [0.5, 0.0, 1.0, -0.25, 1.75, 0.1, 0.37, 0.63, 0.9, 1.0 / 3.0];
```

#### Around the content

Whatever the row holds, the bar, the pane and the area are those of an
empty row: arranging a row changes nothing outside the content area. This
fails if what the row holds moves the bar, the pane or the area.

```rust
#[test]
fn arranging_keeps_the_bar_pane_and_area_whatever_the_row() {
    for (w, h) in [(1200, 800), (MIN_WIDTH, MIN_HEIGHT), (2560, 1440), (0, 0)] {
        for pane_open in [false, true] {
            let l = arrange(w, h, pane_open, Content::None);
            for content in [Content::None, Content::Single, Content::Split { edges: vec![0.5] }, Content::Split { edges: vec![0.8] }] {
                let a = arrange(w, h, pane_open, content.clone());
                assert_eq!((a.bar, a.pane, a.area), (l.bar, l.pane, l.area), "{content:?}");
            }
        }
    }
}
```

#### Two pages

At 50/50 the two pages differ by at most a pixel at every window width and
with the pane open or closed. This fails if rounding favours one side by
more than the odd pixel at some width.

```rust
#[test]
fn fifty_fifty_is_even_at_every_width() {
    for pane_open in [false, true] {
        for w in 300..=3000 {
            let a = split(w, 800, pane_open, 0.5);
            assert_tiles(&a);
            assert!(a.pages[0].width.abs_diff(a.pages[1].width) <= 1, "{a:?}");
        }
    }
}
```

Any other ratio gives the left page that share of the width the pages have
between them. This fails if the ratio is taken of the whole area, divider
included.

```rust
#[test]
fn a_ratio_is_the_left_pages_share() {
    let a = split(1206, 800, false, 0.25);
    assert_tiles(&a);
    // 1200 pixels between the two pages: 300 on the left, 900 on the right.
    assert!(a.pages[0].width.abs_diff(300) <= 1, "{a:?}");
    assert!(a.pages[1].width.abs_diff(900) <= 1, "{a:?}");
}
```

#### Clamping

A ratio of 0 or 1, or past either end, still leaves both pages at least the
minimum width, at its nearest allowed place: the left page at the minimum
for 0 and below, the right page at the minimum for 1 and above. This fails
if the clamp is dropped or applied to only one end.

```rust
#[test]
fn extreme_ratios_leave_both_pages_the_minimum() {
    for ratio in [0.0, -0.25, -1e9, f64::NEG_INFINITY] {
        let a = split(1200, 800, false, ratio);
        assert_tiles(&a);
        assert_eq!(a.pages[0].width, MIN_PAGE_WIDTH, "ratio {ratio}");
    }
    for ratio in [1.0, 1.75, 1e9, f64::INFINITY] {
        let a = split(1200, 800, false, ratio);
        assert_tiles(&a);
        assert_eq!(a.pages[1].width, MIN_PAGE_WIDTH, "ratio {ratio}");
    }
}
```

NaN is laid out like any other ratio, without panicking: it tiles the area,
and the pages are at least the minimum where there's room, equal otherwise.
Which place it gets is not pinned. This fails if a NaN ratio panics or
breaks the tiling.

```rust
#[test]
fn a_nan_ratio_still_lays_out() {
    for pane_open in [false, true] {
        for w in [MIN_WIDTH, 700, 1200] {
            let a = split(w, 800, pane_open, f64::NAN);
            assert_tiles(&a);
            assert_minimums(&a);
        }
    }
}
```

Windows below the minimum, down to zero by zero, are split at the minimum
size like any other layout, without panicking. This fails if `arrange`
stops clamping the window to the minimum.

```rust
#[test]
fn tiny_windows_split_at_the_minimum() {
    for pane_open in [false, true] {
        for ratio in [0.5, 0.0, 1.0] {
            let a = split(0, 0, pane_open, ratio);
            assert_eq!(a, split(MIN_WIDTH, MIN_HEIGHT, pane_open, ratio));
            assert_tiles(&a);
            assert_minimums(&a);
        }
    }
}
```

#### Dragging the divider

The divider's drag reports the pointer's x in window coordinates (spike T3).
`ratio_at` turns it into the ratio whose split centres the divider on x.
`divider_centre` is where the divider's middle is.

```rust
fn divider_centre(a: &Arrangement) -> f64 {
    let d = a.dividers[0];
    d.x as f64 + d.width as f64 / 2.0
}
```

The same x is a different ratio with the pane open, since the area then
starts at the pane's edge: at x = 700 in a 1200-pixel window, the left page
is 697 pixels with the pane closed and 397 with it open (the pane 300
wide, D181). This fails if
`ratio_at` ignores the pane, or centres the divider's edge rather than its
middle.

```rust
#[test]
fn dragging_centres_the_divider_on_the_pointer() {
    let closed = split(1200, 800, false, ratio_at(1200, false, 700.0));
    let open = split(1200, 800, true, ratio_at(1200, true, 700.0));
    assert!((divider_centre(&closed) - 700.0).abs() <= 1.0, "{closed:?}");
    assert!((divider_centre(&open) - 700.0).abs() <= 1.0, "{open:?}");
    assert!(closed.pages[0].width.abs_diff(697) <= 1, "{closed:?}");
    assert!(open.pages[0].width.abs_diff(397) <= 1, "{open:?}");
    assert_ne!(ratio_at(1200, false, 700.0), ratio_at(1200, true, 700.0));
}
```

Dragging to the area's middle gives 50/50, at even and odd widths. This
fails if `ratio_at` and `arrange` disagree on where the middle is.

```rust
#[test]
fn dragging_to_the_middle_is_fifty_fifty() {
    for (w, pane_open) in [(1200, false), (1200, true), (1921, false), (1921, true)] {
        let area = arrange(w, 800, pane_open, Content::None).area;
        let middle = area.x as f64 + area.width as f64 / 2.0;
        let a = split(w, 800, pane_open, ratio_at(w, pane_open, middle));
        assert!(a.pages[0].width.abs_diff(a.pages[1].width) <= 1, "{a:?}");
    }
}
```

`ratio_at` returns a ratio that is on screen: never NaN, and within the
range the minimum widths allow at the current geometry, so the ratio kept
for the split is the one the user sees. `ratio_range` is that range where
the area has room for two minimum pages: from a minimum left page to a
minimum right page, as shares of the available width. Where it hasn't,
there is no range, and `ratio_at` returns 0.5.

```rust
fn ratio_range(w: u32, pane_open: bool) -> Option<(f64, f64)> {
    let avail = available(arrange(w, MIN_HEIGHT, pane_open, Content::None).area);
    (avail >= 2 * MIN_PAGE_WIDTH).then(|| {
        let (min, avail) = (MIN_PAGE_WIDTH as f64, avail as f64);
        (min / avail, (avail - min) / avail)
    })
}
```

`assert_on_screen` checks a ratio against it, allowing for floating-point
rounding.

```rust
fn assert_on_screen(w: u32, pane_open: bool, x: f64, ratio: f64) {
    const EPSILON: f64 = 1e-9;
    match ratio_range(w, pane_open) {
        Some((lo, hi)) => assert!(
            ratio >= lo - EPSILON && ratio <= hi + EPSILON,
            "w {w}, pane {pane_open}, x {x}: ratio {ratio} outside {lo}..={hi}"
        ),
        None => assert_eq!(ratio, 0.5, "w {w}, pane {pane_open}, x {x}"),
    }
}
```

Dragging to the far left of a 1200-pixel window gives the ratio of a minimum
left page, not 0; the far right gives that of a minimum right page, not 1.
Infinite and huge x are the same ends. This fails if `ratio_at` stops
clamping, so a ratio off screen would be kept and the divider would jump on
the next drag.

```rust
#[test]
fn dragging_past_the_ends_gives_the_ends_of_the_range() {
    for pane_open in [false, true] {
        let (lo, hi) = ratio_range(1200, pane_open).unwrap();
        let avail = available(arrange(1200, 800, pane_open, Content::None).area);
        for x in [-1e9, -1e300, f64::NEG_INFINITY, -1.0, 0.0] {
            let ratio = ratio_at(1200, pane_open, x);
            assert!((ratio - lo).abs() < 1e-9, "x {x}: ratio {ratio}, want {lo}");
            assert_eq!(split(1200, 800, pane_open, ratio).pages[0].width, MIN_PAGE_WIDTH, "x {x}");
        }
        for x in [1e9, 1e300, f64::INFINITY, 1200.0, 5000.0] {
            let ratio = ratio_at(1200, pane_open, x);
            assert!((ratio - hi).abs() < 1e-9, "x {x}: ratio {ratio}, want {hi}");
            assert_eq!(split(1200, 800, pane_open, ratio).pages[0].width, avail - MIN_PAGE_WIDTH, "x {x}");
        }
    }
}
```

A NaN x, which the wrapper never gives, is laid out as follows: where
two minimum pages don't fit it gives 0.5, like any x, and elsewhere it
gives a NaN ratio, which `page_edges` casts to 0 and clamps, so the left
page is at its minimum width and the views still tile the area. This
fails if a NaN x panics, or lays out anything but that.

```rust
#[test]
fn a_nan_drag_still_lays_out() {
    for pane_open in [false, true] {
        for w in [0, MIN_WIDTH, 700, 1200, 2560] {
            let ratio = ratio_at(w, pane_open, f64::NAN);
            match ratio_range(w, pane_open) {
                None => assert_eq!(ratio, 0.5, "w {w}, pane {pane_open}"),
                Some(_) => {
                    assert!(ratio.is_nan(), "w {w}, pane {pane_open}: {ratio}");
                    let a = split(w, 800, pane_open, ratio);
                    assert_tiles(&a);
                    assert_minimums(&a);
                    assert_eq!(a.pages.first().map(|r| r.width), Some(MIN_PAGE_WIDTH), "w {w}, pane {pane_open}");
                }
            }
        }
    }
}
```

Across every x from well left of the window to well right of it, at several
widths and with the pane open and closed, `ratio_at` gives a ratio on
screen, and its split centres the divider on x clamped to where the divider
can go: no closer to either edge of the area than a minimum page and half
the divider. Over the pane, or left of the window, that is the leftmost
place. This fails on any x where the divider wouldn't follow the pointer.

```rust
#[test]
fn every_drag_centres_the_divider_once_clamped() {
    let half = DIVIDER_WIDTH as f64 / 2.0;
    for pane_open in [false, true] {
        // 720: narrow, with room for two minimum pages beside the open pane
        // (300 wide since D181; it was 700 beside a 260 pane).
        for w in [720, 1000, 1200, 1679, 2560] {
            let area = arrange(w, 800, pane_open, Content::None).area;
            assert!(available(area) >= 2 * MIN_PAGE_WIDTH);
            let lo = area.x as f64 + MIN_PAGE_WIDTH as f64 + half;
            let hi = (area.x + area.width) as f64 - MIN_PAGE_WIDTH as f64 - half;
            for step in -400..=(w as i32 + 400) {
                let x = step as f64 + 0.25;
                let ratio = ratio_at(w, pane_open, x);
                assert_on_screen(w, pane_open, x, ratio);
                let a = split(w, 800, pane_open, ratio);
                assert_tiles(&a);
                assert_minimums(&a);
                let want = x.clamp(lo, hi);
                assert!((divider_centre(&a) - want).abs() <= 1.0, "x {x}: want {want}: {a:?}");
            }
        }
    }
}
```

Where the area is too narrow for two minimum pages, any drag gives 0.5
without panicking, and the split stays equal. This fails if the narrow case
reaches the clamp, which would panic.

```rust
#[test]
fn dragging_in_a_narrow_area_stays_equal() {
    for x in [f64::NEG_INFINITY, -100.0, 0.0, 300.0, 370.0, 479.0, 2000.0, f64::INFINITY] {
        let ratio = ratio_at(MIN_WIDTH, true, x);
        assert_eq!(ratio, 0.5, "x {x}");
        let a = split(MIN_WIDTH, MIN_HEIGHT, true, ratio);
        assert_tiles(&a);
        assert!(a.pages[0].width.abs_diff(a.pages[1].width) <= 1, "{a:?}");
    }
}
```

#### Whole pixels

Every rectangle is in whole pixels, so rounding could drift: a page could
shrink by a pixel as the window grows, or a pixel could go missing between
the views. A sweep of every window width from 300 to 3000, with the pane open
and closed, at each ratio in `RATIOS` and a few heights, checks that it
doesn't:

- the views tile the area exactly, and stay within the window as laid out
  (windows below the minimum are laid out at the minimum and clipped);
- the minimums hold;
- where the area is wide enough for two minimum pages, the left page has its
  share of the width to within a pixel, so opening or closing the pane, or
  resizing, keeps the ratio (where it isn't, as at the minimum width with
  the pane open, which happens in normal use, the split is equal whatever
  the ratio, and the share is not checked);
- as the window widens by a pixel, neither page narrows, and together they
  widen by exactly that pixel.

The control is that the sweep reaches narrow areas at all. This fails if the
right page is rounded on its own, rather than given what the left leaves.

```rust
#[test]
fn whole_pixels_never_drift_over_window_widths() {
    let mut narrow = 0;
    for pane_open in [false, true] {
        for ratio in RATIOS {
            for h in [MIN_HEIGHT, 900] {
                let mut before: Option<(u32, u32, u32)> = None;
                for w in 300..=3000 {
                    let a = split(w, h, pane_open, ratio);
                    assert_tiles(&a);
                    assert_minimums(&a);
                    if available(a.area) >= 2 * MIN_PAGE_WIDTH {
                        assert_share(&a, ratio);
                    } else {
                        narrow += 1;
                    }
                    let laid_out = w.max(MIN_WIDTH);
                    let (l, r) = (a.pages[0], a.pages[1]);
                    assert!(r.x + r.width <= laid_out && r.y + r.height <= h.max(MIN_HEIGHT), "{a:?}");
                    if let Some((lw, rw, area_w)) = before {
                        assert!(l.width >= lw && r.width >= rw, "w {w}, ratio {ratio}: {a:?}");
                        assert_eq!(l.width + r.width - (lw + rw), a.area.width - area_w, "w {w}, ratio {ratio}");
                    }
                    before = Some((l.width, r.width, a.area.width));
                }
            }
        }
    }
    assert!(narrow > 0, "control: the sweep never reached an area too narrow for two minimum pages");
}
```

A single page and no row are swept the same way: at every width, a single
page is exactly the area, and no row has no views. This fails at any width
where they aren't.

```rust
#[test]
fn single_and_none_hold_at_every_width() {
    for pane_open in [false, true] {
        for w in 300..=3000 {
            let area = arrange(w, 800, pane_open, Content::None).area;
            let a = arrange(w, 800, pane_open, Content::Single);
            assert_eq!((&a.pages, &a.dividers), (&vec![area], &vec![]));
            let a = arrange(w, 800, pane_open, Content::None);
            assert_eq!((a.area, &a.pages, &a.dividers), (area, &vec![], &vec![]));
        }
    }
}
```

#### Very wide windows

No window is this wide, but nothing in the arithmetic should overflow or
panic on the way to `u32::MAX`. At widths doubling from 3000 up to the
largest, and at the largest itself, every row tiles its area, the minimums
hold, and every drag gives a ratio on screen. This fails if any sum in the
layout overflows a `u32`.

```rust
#[test]
fn very_wide_windows_still_tile() {
    let widths = std::iter::successors(Some(3000u32), |w| w.checked_mul(2))
        .chain([u32::MAX - 1, u32::MAX]);
    for w in widths {
        for pane_open in [false, true] {
            let area = arrange(w, 800, pane_open, Content::None).area;
            assert_eq!(arrange(w, 800, pane_open, Content::Single).pages, [area]);
            for ratio in RATIOS.into_iter().chain([f64::NAN]) {
                let a = split(w, 800, pane_open, ratio);
                assert_tiles(&a);
                assert_minimums(&a);
            }
            for x in [f64::NEG_INFINITY, 0.0, w as f64 / 2.0, w as f64, f64::INFINITY] {
                let ratio = ratio_at(w, pane_open, x);
                assert_on_screen(w, pane_open, x, ratio);
                let a = split(w, 800, pane_open, ratio);
                assert_tiles(&a);
                assert_minimums(&a);
            }
        }
    }
}
```

## The messages

These tests check that each view's messages are a closed set: the known
messages parse, and anything else (unknown types or fields, wrong types,
other JSON shapes, oversized text) is dropped.

### The navigation bar

Each of the bar's messages parses into its variant. This fails if a
variant's name or shape changes from what the bar's page sends.

```rust
#[test]
fn accepts_each_known_message() {
    assert_eq!(parse(r#"{"type":"ready"}"#), Some(ChromeMessage::Ready {}));
    assert_eq!(parse(r#"{"type":"back"}"#), Some(ChromeMessage::Back {}));
    assert_eq!(parse(r#"{"type":"forward"}"#), Some(ChromeMessage::Forward {}));
    assert_eq!(parse(r#"{"type":"reload"}"#), Some(ChromeMessage::Reload {}));
    assert_eq!(parse(r#"{"type":"stop"}"#), Some(ChromeMessage::Stop {}));
    assert_eq!(parse(r#"{"type":"new"}"#), Some(ChromeMessage::New {}));
    assert_eq!(
        parse(r#"{"type":"navigate","input":"example.com"}"#),
        Some(ChromeMessage::Navigate { input: "example.com".into(), selection: None })
    );
    assert_eq!(
        parse(r#"{"type":"navigate","input":"example.com","selection":{"start":3,"end":7,"backward":true}}"#),
        Some(ChromeMessage::Navigate {
            input: "example.com".into(),
            selection: Some(FieldSelection { start: 3, end: 7, backward: true })
        })
    );
    assert_eq!(parse(r#"{"type":"navigate","input":"example.com","selection":{"start":3,"end":3,"caret":3}}"#), None);
}
```

New is the bar's (M5 T13; D131, D118): the bar sends `new`, which parses
into the bar's `New`, and the pane, which no longer has New, can't send it.
This fails if the bar's `new` is dropped, or the pane's still parses.

```rust
#[test]
fn new_is_the_bars_not_the_panes() {
    assert_eq!(parse(r#"{"type":"new"}"#), Some(ChromeMessage::New {}));
    assert_eq!(parse_pane(r#"{"type":"new"}"#), None);
}
```

Home is the bar's too (D169, M5 part 2 T7): its Home button sends
`home`, which names nothing (Home acts on the active viewer), so a field
is dropped like any unknown one; the pane can't send it. This fails if
the bar's `home` is dropped, takes a field, or parses from the pane.

```rust
#[test]
fn home_is_the_bars() {
    assert_eq!(parse(r#"{"type":"home"}"#), Some(ChromeMessage::Home {}));
    assert_eq!(parse(r#"{"type":"home","page":"e1"}"#), None);
    assert_eq!(parse_pane(r#"{"type":"home"}"#), None);
}
```

Malformed JSON, and JSON that isn't an object, are dropped. This fails if
`parse` panics on, or accepts, text that isn't a message.

```rust
#[test]
fn drops_malformed_json() {
    for raw in ["", "{", "null", "[]", "\"back\"", "{\"type\":", "{type:'back'}"] {
        assert_eq!(parse(raw), None, "{raw}");
    }
}
```

Unknown types, extra fields (on a variant with fields and on one without),
and a missing `type` are dropped. This fails if `deny_unknown_fields` is removed, or a variant
without fields is written without braces.

```rust
#[test]
fn drops_unknown_types_and_fields() {
    assert_eq!(parse(r#"{"type":"run-shell","cmd":"rm -rf /"}"#), None);
    assert_eq!(parse(r#"{"type":"back","extra":1}"#), None);
    assert_eq!(parse(r#"{"type":"new","kind":"page"}"#), None);
    assert_eq!(parse(r#"{"type":"navigate","input":"a","target":"x"}"#), None);
    assert_eq!(parse(r#"{"kind":"back"}"#), None);
}
```

A non-string or missing `input` is dropped. A blank one is kept: whether
the input is an address is main's `user_address` alone (UB-P2), which
answers a blank one with its notice. This fails if `parse` accepts an
`input` that isn't a string, or checks a string `input` itself.

```rust
#[test]
fn drops_wrong_types() {
    assert_eq!(parse(r#"{"type":"navigate","input":42}"#), None);
    assert_eq!(parse(r#"{"type":"navigate"}"#), None);
    assert_eq!(
        parse(r#"{"type":"navigate","input":"   "}"#),
        Some(ChromeMessage::Navigate { input: "   ".into(), selection: None })
    );
}
```

A message that is valid apart from its size is dropped, and one at exactly
the limit is kept. A navigate whose input is longer than a URL may be, in a
message within the limit, is kept: the URL is bounded once, after
normalizing, by main's `user_address` (UB-P2), which refuses it with its
notice. This fails if the message's size check is dropped from
`parse_within` or is off by one, or if `parse` bounds the input again.

```rust
#[test]
fn drops_oversized_input() {
    let over = "a".repeat(MAX_URL + 1);
    let long_url = format!(r#"{{"type":"navigate","input":"{over}"}}"#);
    let kept = matches!(parse(&long_url), Some(ChromeMessage::Navigate { input, .. }) if input == over);
    assert!(kept, "a navigate of MAX_URL + 1 bytes, within the message limit, is kept");
    let at_limit = "a".repeat(MAX_URL);
    let raw = format!(r#"{{"type":"navigate","input":"{at_limit}"}}"#);
    assert_eq!(parse(&raw), Some(ChromeMessage::Navigate { input: at_limit, selection: None }));
    let full = format!("{:<1$}", r#"{"type":"back"}"#, MAX_MESSAGE_BYTES);
    assert_eq!(full.len(), MAX_MESSAGE_BYTES);
    assert_eq!(parse(&full), Some(ChromeMessage::Back {}));
    // Valid apart from its size: only the size check can drop it.
    let huge = format!(r#"{{"type":"back"}}{}"#, " ".repeat(MAX_MESSAGE_BYTES));
    assert!(serde_json::from_str::<serde_json::Value>(&huge).is_ok());
    assert_eq!(parse(&huge), None);
}
```

The suggestion list's text (D216) is a string, kept at `MAX_URL` and
read as an empty one past it, including when the message itself is
within the message limit, so the list held for shorter text closes
rather than stays for ↑↓ and Return to open (the review of W2 task 5).
An empty string is kept, so the list can close. A move is only
one row up or down. Opening the chosen row names the typed text.
Accepting the
inline completion names the field's text. The list's own
`pick` is not a bar message, and a place past the eight rows is dropped.
This fails if `suggest` is bounded like `navigate` (which is not), not
bounded at all, or dropped past the bound, which leaves the old list
open.

```rust
#[test]
fn suggest_text_is_a_bounded_string() {
    assert_eq!(parse(r#"{"type":"suggest","input":"ex"}"#), Some(ChromeMessage::Suggest { input: "ex".into() }));
    assert_eq!(parse(r#"{"type":"suggest","input":""}"#), Some(ChromeMessage::Suggest { input: String::new() }));
    let at = "a".repeat(MAX_URL);
    let raw = format!(r#"{{"type":"suggest","input":"{at}"}}"#);
    assert!(raw.len() <= MAX_MESSAGE_BYTES);
    assert_eq!(parse(&raw), Some(ChromeMessage::Suggest { input: at }));
    let over = "a".repeat(MAX_URL + 1);
    let raw = format!(r#"{{"type":"suggest","input":"{over}"}}"#);
    assert!(raw.len() <= MAX_MESSAGE_BYTES, "the bound is the string's, not the message's");
    assert_eq!(parse(&raw), Some(ChromeMessage::Suggest { input: String::new() }), "too long closes the list");
    // The path main takes: the parsed message's text to `type_suggest`.
    let history = history_of(&[("https://example.com/a", "", 1), ("https://example.com/b", "", 2)]);
    let mut ui = Ui::new(Navigator::new(), String::new());
    let Some(ChromeMessage::Suggest { input }) = parse(r#"{"type":"suggest","input":"ex"}"#) else { panic!("kept") };
    assert!(ui.type_suggest(&input, &history), "control: the short text opens the list");
    assert!(ui.move_suggest(1), "control: with a row to move to");
    let Some(ChromeMessage::Suggest { input }) = parse(&raw) else { panic!("kept") };
    assert!(ui.type_suggest(&input, &history), "the oversized text closes it");
    assert!(!ui.suggest_open());
    assert!(!ui.move_suggest(1), "no old row to move to");
    assert_eq!(ui.moved_suggestion(), None, "nor to open");
    assert_eq!(ui.chosen_suggestion(&over), None, "Return after ↓ is Return on the typed text");
    assert!(ui.suggest_field().is_none(), "the bar is told the list is closed");
    for raw in [
        r#"{"type":"suggest"}"#,
        r#"{"type":"suggest","input":1}"#,
        r#"{"type":"suggest","input":"a","extra":1}"#,
        r#"{"type":"suggest-move"}"#,
        r#"{"type":"suggest-move","by":0}"#,
        r#"{"type":"suggest-move","by":2}"#,
        r#"{"type":"suggest-move","by":-2}"#,
        r#"{"type":"suggest-move","by":"1"}"#,
        r#"{"type":"suggest-open"}"#,
        r#"{"type":"suggest-open","input":1}"#,
        r#"{"type":"suggest-open","input":"a","url":"file:///"}"#,
        r#"{"type":"suggest-accept"}"#,
        r#"{"type":"suggest-accept","input":1}"#,
        r#"{"type":"suggest-accept","input":"a","url":"file:///"}"#,
        "{",
    ] {
        assert_eq!(parse(raw), None, "malformed: {raw}");
    }
    assert_eq!(parse(r#"{"type":"suggest-move","by":1}"#), Some(ChromeMessage::SuggestMove { by: 1 }));
    assert_eq!(parse(r#"{"type":"suggest-move","by":-1}"#), Some(ChromeMessage::SuggestMove { by: -1 }));
    assert_eq!(parse(r#"{"type":"suggest-open","input":"ex"}"#), Some(ChromeMessage::SuggestOpen { input: "ex".into() }));
    assert_eq!(
        parse(r#"{"type":"suggest-accept","input":"example.com/a"}"#),
        Some(ChromeMessage::SuggestAccept { input: "example.com/a".into() })
    );
    assert_eq!(parse_suggest(r#"{"type":"ready"}"#), Some(SuggestMessage::Ready {}));
    assert_eq!(parse_suggest(r#"{"type":"pick","index":0}"#), Some(SuggestMessage::Pick { index: 0 }));
    assert_eq!(parse_suggest(r#"{"type":"pick","index":7}"#), Some(SuggestMessage::Pick { index: 7 }));
    assert_eq!(parse_suggest(r#"{"type":"pick","index":8}"#), None);
    assert_eq!(parse_suggest(r#"{"type":"pick"}"#), None);
    assert_eq!(parse_suggest(r#"{}"#), None);
    assert_eq!(parse(r#"{"type":"pick","index":0}"#), None, "a row's press is the list's, not the bar's");
    assert_eq!(parse_suggest(r#"{"type":"suggest","input":"a"}"#), None, "the list cannot type");
}
```

The right pane's notices' messages (the Human, 2026-12-04) are a closed set of
its own, checked as the others are: `act` names a notice by its number
and one of `NoticeAction`'s names, `acknowledge` the number alone,
`acknowledge-all` and `close` nothing, `sort` only whether newest first. Any other
name, an id that isn't a whole number, or a field more is refused; the
bar's messages name no notice at all (its bell, `toggle-notices`, names
nothing), the old bar's notice messages are refused, and neither the
bar nor the Sidebar can send the pane's. This fails if a view could name
an action no kind has, send anything but a number for a notice, or send
another view's notice messages.

```rust
#[test]
fn the_notice_messages_are_names_and_numbers_only() {
    assert_eq!(
        parse_notices(r#"{"type":"act","id":3,"action":"trust-now"}"#),
        Some(NoticesMessage::Act { id: 3, action: NoticeAction::TrustNow })
    );
    assert_eq!(
        parse_notices(r#"{"type":"act","id":1,"action":"settings"}"#),
        Some(NoticesMessage::Act { id: 1, action: NoticeAction::Settings })
    );
    assert_eq!(parse_notices(r#"{"type":"acknowledge","id":2}"#), Some(NoticesMessage::Acknowledge { id: 2 }));
    assert_eq!(parse_notices(r#"{"type":"acknowledge-all"}"#), Some(NoticesMessage::AcknowledgeAll {}));
    assert_eq!(parse_notices(r#"{"type":"sort","newest":false}"#), Some(NoticesMessage::Sort { newest: false }));
    assert_eq!(parse_notices(r#"{"type":"ready"}"#), Some(NoticesMessage::Ready {}));
    assert_eq!(parse_notices(r#"{"type":"close"}"#), Some(NoticesMessage::Close {}));
    for raw in [
        r#"{"type":"act","id":1}"#,
        r#"{"type":"act","action":"trust-now"}"#,
        r#"{"type":"act","id":1,"action":"trust"}"#,
        r#"{"type":"act","id":1,"action":"TrustNow"}"#,
        r#"{"type":"act","id":1,"action":"toggle-trust"}"#,
        r#"{"type":"act","id":1,"action":"acknowledge"}"#,
        r#"{"type":"act","id":"1","action":"settings"}"#,
        r#"{"type":"act","id":-1,"action":"settings"}"#,
        r#"{"type":"act","id":1.5,"action":"settings"}"#,
        r#"{"type":"act","id":1,"action":"settings","text":"x"}"#,
        r#"{"type":"acknowledge"}"#,
        r#"{"type":"acknowledge","id":"1"}"#,
        r#"{"type":"acknowledge","id":1,"action":"settings"}"#,
        r#"{"type":"acknowledge-all","id":1}"#,
        r#"{"type":"sort"}"#,
        r#"{"type":"sort","newest":"yes"}"#,
        r#"{"type":"sort","newest":true,"by":1}"#,
        r#"{"type":"close","id":1}"#,
        r#"{"type":"toggle-notices"}"#,
        r#"["act",1,"settings"]"#,
    ] {
        assert_eq!(parse_notices(raw), None, "malformed: {raw}");
    }
    assert_eq!(parse(r#"{"type":"toggle-right-pane"}"#), Some(ChromeMessage::ToggleRightPane {}));
    for old in [
        r#"{"type":"toggle-notices"}"#,
        r#"{"type":"toggle-right-pane","open":true}"#,
        r#"{"type":"notice-action","id":1,"action":"trust-now"}"#,
        r#"{"type":"notice-close","id":1}"#,
        r#"{"type":"notice-step","by":1}"#,
        r#"{"type":"notice-panel","open":true}"#,
        r#"{"type":"act","id":1,"action":"trust-now"}"#,
        r#"{"type":"acknowledge-all"}"#,
    ] {
        assert_eq!(parse(old), None, "not the bar's: {old}");
        assert_eq!(parse_pane(old), None, "not the Sidebar's: {old}");
    }
    assert_eq!(parse_notices(r#"{"type":"navigate","input":"example.com"}"#), None, "the bar's alone");
}
```

### The menu pane

The pane's messages are the navigator's operations (D37, D40, D41, D43,
D178, D179): `ready`, `select` a row, `move` a row to a place, `move-page`
a page to a place in a row (its own, to reorder it, or another, to join
it), `move-out` a page into a new row at a place in the list, `close` a
page. A `select` from a click on a page's pill names that page too
(`page`), which the click makes the active viewer (D176, F14). `pair` and
`unpair` are gone (D179). Each shape parses into its
variant, with its fields as given, in any order. The longest id `valid_id`
takes, nine digits, is accepted. This fails if a message the pane sends no
longer parses. (M5 part 2's T0b wrote this before the code: `move-page`
and `move-out`, with their fields `at` and `to`, are the names the tests
expect.)

```rust
#[test]
fn each_pane_message_parses() {
    assert_eq!(parse_pane(r#"{"type":"ready"}"#), Some(PaneMessage::Ready {}));
    assert_eq!(parse_pane(r#"{"type":"move","row":"e4","to":0}"#), Some(PaneMessage::Move { row: "e4".into(), to: 0 }));
    assert_eq!(parse_pane(r#"{"type":"move","row":"e4","to":7}"#), Some(PaneMessage::Move { row: "e4".into(), to: 7 }));
    for at in [0, 1, 2] {
        assert_eq!(
            parse_pane(&format!(r#"{{"type":"move-page","page":"e3","row":"e2","at":{at}}}"#)),
            Some(PaneMessage::MovePage { page: "e3".into(), row: "e2".into(), at })
        );
    }
    assert_eq!(parse_pane(r#"{"type":"move-out","page":"e3","to":4}"#), Some(PaneMessage::MoveOut { page: "e3".into(), to: 4 }));
    assert_eq!(parse_pane(r#"{"type":"close","page":"e1"}"#), Some(PaneMessage::Close { page: "e1".into() }));
    assert_eq!(parse_pane(r#"{"type":"select","row":"e2"}"#), Some(PaneMessage::Select { row: "e2".into(), page: None }));
    assert_eq!(
        parse_pane(r#"{"type":"select","row":"e2","page":"e3"}"#),
        Some(PaneMessage::Select { row: "e2".into(), page: Some("e3".into()) })
    );
    assert_eq!(parse_pane(r#"{"type":"press","row":"e2"}"#), Some(PaneMessage::Press { row: "e2".into(), page: None }));
    assert_eq!(
        parse_pane(r#"{"type":"press","row":"e2","page":"e3"}"#),
        Some(PaneMessage::Press { row: "e2".into(), page: Some("e3".into()) })
    );
    // Fields in another order are the same message.
    assert_eq!(
        parse_pane(r#"{"at":1,"row":"e2","page":"e3","type":"move-page"}"#),
        Some(PaneMessage::MovePage { page: "e3".into(), row: "e2".into(), at: 1 })
    );
    // The longest id `valid_id` takes: nine digits.
    assert_eq!(parse_pane(r#"{"type":"close","page":"e999999999"}"#), Some(PaneMessage::Close { page: "e999999999".into() }));
}
```

A pane message may carry its number, `seq` (the pane numbers its drops,
so it can tell Rust's answer to one): read with it, as a whole number of
0 or more, and the message's own fields still read as before. An unknown
field beside it is still refused, as is a `seq` that isn't such a number,
and the number changes nothing in the message (`parse_pane` gives the
same message, without it). The pane's state says the last number handled
(`handled`), 0 before any.

```rust
#[test]
fn a_pane_message_carries_its_number() {
    let m = PaneMessage::MovePage { page: "e3".into(), row: "e2".into(), at: 1 };
    let raw = r#"{"type":"move-page","page":"e3","row":"e2","at":1,"seq":7}"#;
    assert_eq!(parse_pane_numbered(raw), Some((m.clone(), Some(7))));
    assert_eq!(parse_pane(raw), Some(m.clone()));
    assert_eq!(parse_pane_numbered(r#"{"seq":0,"type":"move-out","page":"e3","to":4}"#),
               Some((PaneMessage::MoveOut { page: "e3".into(), to: 4 }, Some(0))));
    assert_eq!(parse_pane_numbered(r#"{"type":"move-page","page":"e3","row":"e2","at":1}"#), Some((m, None)));
    assert_eq!(parse_pane_numbered(r#"{"type":"ready"}"#), Some((PaneMessage::Ready {}, None)));
    for bad in [
        r#"{"type":"move-page","page":"e3","row":"e2","at":1,"seq":7,"extra":1}"#,
        r#"{"type":"move-page","page":"e3","row":"e2","at":1,"seq":-1}"#,
        r#"{"type":"move-page","page":"e3","row":"e2","at":1,"seq":"7"}"#,
        r#"{"type":"move-page","page":"e3","row":"e2","at":1,"seq":1.5}"#,
        r#"{"type":"ready","extra":1}"#,
        r#"{"type":"move-page","page":"x3","row":"e2","at":1,"seq":7}"#,
    ] {
        assert_eq!(parse_pane_numbered(bad), None, "{bad}");
    }
    let mut ui = Ui::new(sample(), String::new());
    assert_eq!(ui.pane(|_| false).handled, 0);
    ui.set_pane_handled(7);
    assert_eq!(ui.pane(|_| false).handled, 7);
}
```

A numbered message that is refused still has its number read
(`refused_pane_seq`), so Rust can answer it and the pane doesn't wait
for ever: a drop with a place out of range, an unknown type, an id not
an id. A message that parses has none (it is answered as handled), nor
has one whose number isn't a whole number, or that isn't JSON, or is
longer than a message may be. This fails if a refused drop's number is
lost, or a number is read from what isn't one.

```rust
#[test]
fn a_refused_numbered_message_keeps_its_number() {
    for (raw, seq) in [
        (r#"{"seq":7,"type":"move-out-to","page":"e5","section":"e20","at":-1}"#, 7),
        (r#"{"type":"no-such","seq":3}"#, 3),
        (r#"{"type":"move-page","page":"x3","row":"e2","at":1,"seq":9}"#, 9),
    ] {
        assert_eq!(parse_pane_numbered(raw), None, "{raw}");
        assert_eq!(refused_pane_seq(raw), Some(seq), "{raw}");
    }
    let long = format!(r#"{{"type":"move-page","seq":1,"page":"{}"}}"#, "e".repeat(MAX_MESSAGE_BYTES));
    for none in [
        r#"{"type":"move-page","page":"e3","row":"e2","at":1,"seq":7}"#,
        r#"{"type":"move-out-to","page":"e5","at":-1}"#,
        r#"{"type":"move-out-to","page":"e5","at":-1,"seq":-1}"#,
        r#"{"type":"move-out-to","page":"e5","at":-1,"seq":"7"}"#,
        r#"{"type":"move-out-to","page":"e5","at":-1,"seq":1.5}"#,
        "not json",
        long.as_str(),
    ] {
        assert_eq!(refused_pane_seq(none), None, "{none}");
    }
}
```

Every id a pane message carries, a row's or a page's, is checked by
`valid_id`: `e` and one to nine digits, not starting with 0. `BAD_IDS` are
ids it refuses.

```rust
// Ids `valid_id` refuses: empty, no digits, no `e`, a leading zero, ten
// digits, a capital, a sign, a path, spaces, other characters after the
// digits, and a non-ASCII digit.
const BAD_IDS: &[&str] =
    &["", "e", "1", "x1", "e0", "e01", "e1234567890", "E1", "e-1", "e+1", "../etc", " e1", "e1 ", "e1x", "e1/2", "e١"];
```

Each field that holds an id is tried with each bad id, while the message's
other fields are good, and an id that isn't a string is tried too. This
fails if the check is left off any one field in `parse_pane`.

```rust
#[test]
fn every_id_field_is_checked() {
    for bad in BAD_IDS {
        let id = serde_json::to_string(bad).unwrap();
        let messages = [
            format!(r#"{{"type":"select","row":{id}}}"#),
            format!(r#"{{"type":"move","row":{id},"to":0}}"#),
            format!(r#"{{"type":"move-page","page":{id},"row":"e2","at":0}}"#),
            format!(r#"{{"type":"move-page","page":"e3","row":{id},"at":0}}"#),
            format!(r#"{{"type":"move-out","page":{id},"to":0}}"#),
            format!(r#"{{"type":"close","page":{id}}}"#),
            format!(r#"{{"type":"select","row":"e2","page":{id}}}"#),
            format!(r#"{{"type":"press","row":{id}}}"#),
            format!(r#"{{"type":"press","row":"e2","page":{id}}}"#),
        ];
        for raw in &messages {
            assert_eq!(parse_pane(raw), None, "{raw}");
        }
    }
    // An id must be a string.
    assert_eq!(parse_pane(r#"{"type":"select","row":2}"#), None);
    assert_eq!(parse_pane(r#"{"type":"close","page":null}"#), None);
    assert_eq!(parse_pane(r#"{"type":"close","page":["e1"]}"#), None);
    assert_eq!(parse_pane(r#"{"type":"move-out","page":3,"to":0}"#), None);
    assert_eq!(parse_pane(r#"{"type":"select","row":"e2","page":4}"#), None);
    assert_eq!(parse_pane(r#"{"type":"press","row":2}"#), None);
    assert_eq!(parse_pane(r#"{"type":"press","row":"e2","page":4}"#), None);
}
```

A place, a row's in the list (`move`'s and `move-out`'s `to`) or a page's
in a row (`move-page`'s `at`), is a non-negative integer; a negative
number, a fraction, a number written as a float, a string, a side's name
or a missing place is refused. This fails if a place is read loosely, for
instance as a float, or as a side.

```rust
#[test]
fn a_bad_place_is_refused() {
    for place in ["-1", "-0.5", "1.5", "1.0", "1e2", r#""1""#, r#""left""#, r#""right""#, "null", "true", "[1]"] {
        for raw in [
            format!(r#"{{"type":"move","row":"e2","to":{place}}}"#),
            format!(r#"{{"type":"move-page","page":"e3","row":"e2","at":{place}}}"#),
            format!(r#"{{"type":"move-out","page":"e3","to":{place}}}"#),
        ] {
            assert_eq!(parse_pane(&raw), None, "{raw}");
        }
    }
    assert_eq!(parse_pane(r#"{"type":"move","row":"e2"}"#), None, "a missing place");
    assert_eq!(parse_pane(r#"{"type":"move-page","page":"e3","row":"e2"}"#), None, "a missing place");
    assert_eq!(parse_pane(r#"{"type":"move-out","page":"e3"}"#), None, "a missing place");
}
```

A message with a field its variant doesn't have is refused, the field-less
`ready` included, and so is one missing a field it needs (a `select`
may name a `page` since T1, D176, and so may a `press`, which
`each_pane_message_parses` checks; nothing more). This
fails if `deny_unknown_fields` is removed from the pane's messages, or
`ready` is written without braces.

```rust
#[test]
fn extra_or_missing_fields_are_refused() {
    for raw in [
        r#"{"type":"ready","row":"e2"}"#,
        r#"{"type":"select","row":"e2","side":"left"}"#,
        r#"{"type":"select","row":"e2","page":"e1","at":0}"#,
        r#"{"type":"press","row":"e2","page":"e1","at":0}"#,
        r#"{"type":"press"}"#,
        r#"{"type":"press","page":"e1"}"#,
        r#"{"type":"move","row":"e2","to":0,"folder":"x"}"#,
        r#"{"type":"move-page","page":"e3","row":"e2","at":0,"side":"left"}"#,
        r#"{"type":"move-page","page":"e3","row":"e2","at":0,"to":0}"#,
        r#"{"type":"move-out","page":"e3","to":0,"row":"e2"}"#,
        r#"{"type":"close","page":"e1","row":"e2"}"#,
        r#"{"type":"close","page":"e1","id":"e1"}"#,
        r#"{"type":"select"}"#,
        r#"{"type":"select","page":"e1"}"#,
        r#"{"type":"move","to":0}"#,
        r#"{"type":"move-page","row":"e2","at":0}"#,
        r#"{"type":"move-page","page":"e3","at":0}"#,
        r#"{"type":"move-out","to":0}"#,
        r#"{"type":"close"}"#,
        r#"{"type":"close","row":"e2"}"#,
    ] {
        assert_eq!(parse_pane(raw), None, "{raw}");
    }
}
```

The drag's moves by section (`move-to`, `move-out-to`) and the sections'
own messages (M6) parse into their variants: a move's `section` left out
or null is the list, and an id there must have the navigator's form, as
every id must. A rename's name may be empty or up to `MAX_TITLE_CHARS`
characters, counted as characters, not bytes; one character more, or a
control character (a line break, a tab), is refused. Each section message
names its list (`open` or `favorites`) and refuses one without it, with
another list, or with a field it doesn't have and a missing one, as the
others do. This
fails if a message the pane sends for a section no longer parses, a name
the pane's field can't make gets through, or a move by section carries an
id of another form.

```rust
#[test]
fn the_sections_messages_parse_and_are_checked() {
    let move_to = |section: Option<&str>| PaneMessage::MoveTo { row: "e4".into(), section: section.map(Into::into), at: 2 };
    assert_eq!(parse_pane(r#"{"type":"move-to","row":"e4","section":"e9","at":2}"#), Some(move_to(Some("e9"))));
    assert_eq!(parse_pane(r#"{"type":"move-to","row":"e4","at":2}"#), Some(move_to(None)));
    assert_eq!(parse_pane(r#"{"type":"move-to","row":"e4","section":null,"at":2}"#), Some(move_to(None)));
    assert_eq!(
        parse_pane(r#"{"type":"move-out-to","page":"e3","section":"e9","at":0}"#),
        Some(PaneMessage::MoveOutTo { page: "e3".into(), section: Some("e9".into()), at: 0 })
    );
    let open = SectionList::Open;
    let favorites = SectionList::Favorites;
    assert_eq!(parse_pane(r#"{"type":"new-section","list":"open"}"#), Some(PaneMessage::NewSection { list: open }));
    assert_eq!(parse_pane(r#"{"type":"new-section","list":"favorites"}"#), Some(PaneMessage::NewSection { list: favorites }));
    assert_eq!(
        parse_pane(r#"{"type":"rename-section","list":"open","section":"e9","name":"Work"}"#),
        Some(PaneMessage::RenameSection { list: open, section: "e9".into(), name: "Work".into() })
    );
    assert_eq!(
        parse_pane(r#"{"type":"rename-section","list":"favorites","section":"e9","name":"Work"}"#),
        Some(PaneMessage::RenameSection { list: favorites, section: "e9".into(), name: "Work".into() })
    );
    assert_eq!(
        parse_pane(r#"{"type":"delete-section","list":"open","section":"e9"}"#),
        Some(PaneMessage::DeleteSection { list: open, section: "e9".into() })
    );
    assert_eq!(
        parse_pane(r#"{"type":"collapse-section","list":"favorites","section":"e9","collapsed":true}"#),
        Some(PaneMessage::CollapseSection { list: favorites, section: "e9".into(), collapsed: true })
    );
    assert_eq!(
        parse_pane(r#"{"type":"move-section","list":"open","section":"e9","at":0,"seq":3}"#),
        Some(PaneMessage::MoveSection { list: open, section: "e9".into(), at: 0 })
    );
    let rename = |name: &str| parse_pane(&serde_json::json!({ "type": "rename-section", "list": "open", "section": "e9", "name": name }).to_string());
    assert!(rename("").is_some(), "an empty name: the pane decides how to show one");
    assert!(rename(&"é".repeat(MAX_TITLE_CHARS)).is_some(), "the longest name, counted in characters");
    for bad in [&"x".repeat(MAX_TITLE_CHARS + 1), "two\nlines", "a\ttab", "nul\u{0}"] {
        assert_eq!(rename(bad), None, "{bad:?}");
    }
    for raw in [
        r#"{"type":"move-to","row":"e4","section":"work","at":2}"#,
        r#"{"type":"move-to","row":"r4","at":2}"#,
        r#"{"type":"move-out-to","page":"e3","section":"","at":0}"#,
        r#"{"type":"move-to","row":"e4","section":"e9"}"#,
        r#"{"type":"move-to","row":"e4","section":"e9","at":-1}"#,
        r#"{"type":"new-section"}"#,
        r#"{"type":"new-section","list":"history"}"#,
        r#"{"type":"new-section","list":"Open"}"#,
        r#"{"type":"new-section","name":"x"}"#,
        r#"{"type":"new-section","list":"open","name":"x"}"#,
        r#"{"type":"new-section","list":"open","at":0}"#,
        r#"{"type":"rename-section","section":"e9","name":"Work"}"#,
        r#"{"type":"rename-section","list":"open","section":"e9"}"#,
        r#"{"type":"rename-section","list":"open","section":"e9","name":7}"#,
        r#"{"type":"rename-section","list":"open","section":"s9","name":"x"}"#,
        r#"{"type":"rename-section","list":"rows","section":"e9","name":"x"}"#,
        r#"{"type":"delete-section","list":"open","section":"e9","rows":true}"#,
        r#"{"type":"delete-section","list":"open"}"#,
        r#"{"type":"collapse-section","list":"favorites","section":"e9"}"#,
        r#"{"type":"collapse-section","list":"favorites","section":"e9","collapsed":"yes"}"#,
        r#"{"type":"move-section","list":"open","section":"e9"}"#,
        r#"{"type":"move-section","list":"open","section":"x","at":0}"#,
    ] {
        assert_eq!(parse_pane(raw), None, "{raw}");
    }
}
```

The pane's old messages are gone: `show`, `new-page`, `new-terminal`,
`delete`, `close` by `id`, and `pair` and `unpair` (D179), in the shapes
the pane sent them. Their names in other cases, and the variant
names as Rust spells them, are refused too, as are other views' messages:
the bar's are not accepted from the pane, nor the pane's from the bar or a
terminal. This fails if an old message comes back, or the views' message
sets are merged.

```rust
#[test]
fn old_and_other_messages_are_refused() {
    for raw in [
        r#"{"type":"show","id":"e3"}"#,
        r#"{"type":"new-page"}"#,
        r#"{"type":"new-terminal"}"#,
        r#"{"type":"delete","id":"e3"}"#,
        r#"{"type":"close","id":"e3"}"#,
        r#"{"type":"pair","page":"e3","row":"e2","side":"left"}"#,
        r#"{"type":"pair","page":"e3","row":"e2","side":"right"}"#,
        r#"{"type":"unpair","row":"e2"}"#,
        r#"{"type":"MovePage","page":"e3","row":"e2","at":0}"#,
        r#"{"type":"move_page","page":"e3","row":"e2","at":0}"#,
        r#"{"type":"New"}"#,
        r#"{"type":"Select","row":"e2"}"#,
        r#"{"type":"SELECT","row":"e2"}"#,
        r#"{"type":"new_terminal"}"#,
        r#"{"type":"navigate","input":"x"}"#,
        r#"{"type":"toggle-pane"}"#,
        r#"{"type":"input","data":"x"}"#,
    ] {
        assert_eq!(parse_pane(raw), None, "{raw}");
    }
    for raw in [r#"{"type":"select","row":"e2"}"#, r#"{"type":"close","page":"e1"}"#] {
        assert_eq!(parse(raw), None, "the bar can't send pane messages: {raw}");
        assert_eq!(parse_terminal(raw), None, "a terminal can't send pane messages: {raw}");
    }
    assert_eq!(parse_terminal(r#"{"type":"new"}"#), None, "a terminal can't send the bar's new");
}
```

### A drag's preview

A drag's `preview` (the Human's ruling S4) names the drop the pane shows,
as the message its release would send, or null, or nothing, for none;
only a drop may be named, with ids of the navigator's form, written as an
object. A preview's number is read as any message's is, and changes
nothing. This fails if a preview could carry a select, a close, another
preview or a malformed id, or a drop written in another shape, into Rust,
or if a well-formed one were dropped.

```rust
#[test]
fn a_preview_names_a_drop_or_nothing() {
    let drop = |m: PaneMessage| Some(PaneMessage::Preview { drop: Some(Box::new(m)) });
    assert_eq!(parse_pane(r#"{"type":"preview","drop":null}"#), Some(PaneMessage::Preview { drop: None }));
    assert_eq!(parse_pane(r#"{"type":"preview"}"#), Some(PaneMessage::Preview { drop: None }));
    assert_eq!(
        parse_pane(r#"{"type":"preview","drop":{"type":"move-page","page":"e3","row":"e2","at":1}}"#),
        drop(PaneMessage::MovePage { page: "e3".into(), row: "e2".into(), at: 1 })
    );
    assert_eq!(
        parse_pane(r#"{"type":"preview","drop":{"type":"move-out-to","page":"e3","section":"e9","at":0}}"#),
        drop(PaneMessage::MoveOutTo { page: "e3".into(), section: Some("e9".into()), at: 0 })
    );
    assert_eq!(
        parse_pane(r#"{"type":"preview","drop":{"type":"move-to","row":"e2","at":4}}"#),
        drop(PaneMessage::MoveTo { row: "e2".into(), section: None, at: 4 })
    );
    assert_eq!(
        parse_pane(r#"{"type":"preview","drop":{"type":"move-section","list":"open","section":"e9","at":0}}"#),
        drop(PaneMessage::MoveSection { list: SectionList::Open, section: "e9".into(), at: 0 })
    );
    for raw in [
        r#"{"type":"preview","drop":null,"seq":3}"#,
        r#"{"type":"preview","drop":{"type":"move-to","row":"e2","at":4},"seq":3}"#,
        r#"{"type":"end-press","seq":3}"#,
    ] {
        assert_eq!(parse_pane_numbered(raw), None, "never numbered: {raw}");
        assert_eq!(refused_pane_seq(raw), Some(3), "but answered: {raw}");
    }
    for raw in [
        r#"{"type":"preview","drop":{"type":"select","row":"e2"}}"#,
        r#"{"type":"preview","drop":{"type":"press","row":"e2"}}"#,
        r#"{"type":"preview","drop":{"type":"close","page":"e2"}}"#,
        r#"{"type":"preview","drop":{"type":"ready"}}"#,
        r#"{"type":"preview","drop":{"type":"preview","drop":null}}"#,
        r#"{"type":"preview","drop":{"type":"preview","drop":{"type":"move-to","row":"e2","at":4}}}"#,
        r#"{"type":"preview","drop":{"type":"move-page","page":"../x","row":"e2","at":1}}"#,
        r#"{"type":"preview","drop":{"type":"move-out-to","page":"e3","section":"s1","at":0}}"#,
        r#"{"type":"preview","drop":{"type":"move-page","page":"e3","row":"e2","at":1,"extra":1}}"#,
        r#"{"type":"preview","drop":{"type":"move-page","page":"e3","row":"e2","at":-1}}"#,
        r#"{"type":"preview","drop":["move-to","e2",null,4]}"#,
        r#"{"type":"preview","drop":"move-to"}"#,
        r#"{"type":"preview","drop":null,"extra":1}"#,
    ] {
        assert_eq!(parse_pane(raw), None, "{raw}");
    }
}
```

### Which viewer an answer is for

A late answer (Open File…'s picker) goes only to the viewer that asked:
the same page in the same view. This fails if a page replaced in its
place while the picker was up (a new document made there: the same id,
a new view) gets the file, or another page, or a lane made from the
empty view, or the empty view after a page was selected.

```rust
#[test]
fn a_late_answer_goes_only_to_the_viewer_that_asked() {
    let at = |page: Option<&str>, gen: Option<u64>| Asker { page: page.map(str::to_string), gen };
    assert!(answer_goes(&at(Some("e3"), Some(7)), &at(Some("e3"), Some(7))), "the same page in the same view");
    assert!(answer_goes(&at(None, Some(2)), &at(None, Some(2))), "the empty view, unchanged");
    assert!(!answer_goes(&at(Some("e3"), Some(7)), &at(Some("e3"), Some(8))), "replaced in its place");
    assert!(!answer_goes(&at(Some("e3"), Some(7)), &at(Some("e5"), Some(7))), "another page");
    assert!(!answer_goes(&at(None, Some(2)), &at(Some("e1"), Some(3))), "a lane made from the empty view");
    assert!(!answer_goes(&at(Some("e1"), Some(3)), &at(None, Some(2))), "nothing selected now");
    assert!(!answer_goes(&at(Some("e3"), Some(7)), &at(Some("e3"), None)), "its view gone");
}
```

### The launcher's messages

The start page (D290) may say it is `ready`, or that its search box was
pressed (`search`), which names nothing: main gives the address field the
keyboard, so typed text never crosses the launcher's channel. Each
parses; with a field beside the type (any field: a search's text, a
page, a URL), of another case, another view's message, not an object,
or over the size limit, it is dropped. The cards' messages that went
with the cards (`terminal`, `open-file`, `open-table`, `new-markdown`)
are refused, and the launcher's messages are not accepted from the bar,
the pane or a terminal. The bar's field says only whether it has the
keyboard (`field-focus`), which the launcher can't say. This fails if
the launcher can send anything more, or another view can send the
launcher's.

```rust
#[test]
fn the_launchers_messages_parse_and_nothing_else_does() {
    assert_eq!(parse_launcher(r#"{"type":"ready"}"#), Some(LauncherMessage::Ready {}));
    assert_eq!(parse_launcher(r#"{"type":"search"}"#), Some(LauncherMessage::Search {}));
    let padded = format!(r#"{{"type":"search"{}}}"#, " ".repeat(MAX_MESSAGE_BYTES));
    for raw in [
        r#"{"type":"terminal"}"#,
        r#"{"type":"open-file"}"#,
        r#"{"type":"open-table"}"#,
        r#"{"type":"new-markdown"}"#,
        r#"{"type":"search","input":"x"}"#,
        r#"{"type":"search","text":""}"#,
        r#"{"type":"search","query":"cats"}"#,
        r#"{"type":"search","url":"https://a.example/"}"#,
        r#"{"type":"search","page":"e1"}"#,
        r#"{"type":"Search"}"#,
        r#"{"type":"new"}"#,
        r#"{"type":"navigate","input":"x"}"#,
        r#"{"type":"input","data":"x"}"#,
        r#"["search"]"#,
        r#""search""#,
        r#"{"type":"search","type":"search"}"#,
        padded.as_str(),
    ] {
        assert_eq!(parse_launcher(raw), None, "{raw:.60}");
    }
    assert_eq!(parse_launcher(&format!(r#"{{"type":"search"}}{}"#, " ".repeat(MAX_MESSAGE_BYTES - 17))), Some(LauncherMessage::Search {}),
        "control: at the limit, it is read");
    assert_eq!(parse(r#"{"type":"search"}"#), None, "the bar can't send the launcher's message");
    assert_eq!(parse_pane(r#"{"type":"search"}"#), None, "the pane can't send the launcher's message");
    assert_eq!(parse_terminal(r#"{"type":"search"}"#), None, "a terminal can't send the launcher's message");
    assert_eq!(parse(r#"{"type":"field-focus","focused":true}"#), Some(ChromeMessage::FieldFocus { focused: true }));
    assert_eq!(parse(r#"{"type":"field-focus","focused":false}"#), Some(ChromeMessage::FieldFocus { focused: false }));
    for raw in [r#"{"type":"field-focus"}"#, r#"{"type":"field-focus","focused":1}"#, r#"{"type":"field-focus","focused":true,"input":"x"}"#] {
        assert_eq!(parse(raw), None, "{raw}: the bar's field says only whether it is focused");
    }
    assert_eq!(parse_launcher(r#"{"type":"field-focus","focused":true}"#), None, "the start page can't say the field's focus");
}
```

### Realistic sizes

A long but ordinary address is accepted. This fails if the bar's limit is
set too low for ordinary use. A large paste is the viewer's
(`viewer.tests.md`).

```rust
#[test]
fn realistic_sizes_are_accepted() {
    let url = format!("https://example.com/?q={}", "a".repeat(4000));
    let raw = format!(r#"{{"type":"navigate","input":"{url}"}}"#);
    assert_eq!(parse(&raw), Some(ChromeMessage::Navigate { input: url, selection: None }));
}
```

### Shapes other than an object with a string `type`

For each view, the array forms serde's tagged enums would otherwise accept
are dropped, as are scalars, `null`, and objects whose `type` is not a
string. Each test first checks that the object form of the same messages
parses, so a test can't pass by dropping everything. The list of shapes is
shared; its comment says what it holds.

```rust
// Shapes other than a JSON object with a string `type`: arrays (which
// serde's internally tagged enums would read as `[type, fields...]`),
// scalars, null, and objects whose `type` is not a string.
const NOT_AN_OBJECT_WITH_A_STRING_TYPE: &[&str] = &[
    "\"ready\"",
    "42",
    "null",
    "true",
    "false",
    "[]",
    r#"{"type":1}"#,
    r#"{"type":null}"#,
    r#"{"type":true}"#,
    r#"{"type":["ready"]}"#,
    r#"{"type":{"ready":null}}"#,
];
```

For the bar, this fails if `parse_within`'s shape check is removed.

```rust
#[test]
fn bar_drops_messages_that_are_not_objects_with_a_string_type() {
    // Positive control: the object forms of the same messages parse.
    assert_eq!(parse(r#"{"type":"ready"}"#), Some(ChromeMessage::Ready {}));
    assert_eq!(parse(r#"{"type":"navigate","input":"example.com"}"#), Some(ChromeMessage::Navigate { input: "example.com".into(), selection: None }));
    for raw in [r#"["ready"]"#, r#"["back"]"#, r#"["toggle-pane"]"#, r#"["navigate","example.com"]"#] {
        assert_eq!(parse(raw), None, "array form must be dropped: {raw}");
    }
    for raw in NOT_AN_OBJECT_WITH_A_STRING_TYPE {
        assert_eq!(parse(raw), None, "{raw}");
    }
}
```

The same for the pane.

```rust
#[test]
fn pane_drops_messages_that_are_not_objects_with_a_string_type() {
    // Positive control: the object forms of the same messages parse.
    assert_eq!(parse_pane(r#"{"type":"ready"}"#), Some(PaneMessage::Ready {}));
    assert_eq!(parse_pane(r#"{"type":"select","row":"e2"}"#), Some(PaneMessage::Select { row: "e2".into(), page: None }));
    assert_eq!(parse_pane(r#"{"type":"close","page":"e1"}"#), Some(PaneMessage::Close { page: "e1".into() }));
    assert_eq!(parse_pane(r#"{"type":"move","row":"e2","to":0}"#), Some(PaneMessage::Move { row: "e2".into(), to: 0 }));
    assert_eq!(
        parse_pane(r#"{"type":"move-page","page":"e1","row":"e2","at":0}"#),
        Some(PaneMessage::MovePage { page: "e1".into(), row: "e2".into(), at: 0 })
    );
    assert_eq!(parse_pane(r#"{"type":"move-out","page":"e1","to":0}"#), Some(PaneMessage::MoveOut { page: "e1".into(), to: 0 }));
    for raw in [
        r#"["ready"]"#,
        r#"["new"]"#,
        r#"["select","e2"]"#,
        r#"["close","e1"]"#,
        r#"["move","e2",0]"#,
        r#"["move-page","e1","e2",0]"#,
        r#"["move-out","e1",0]"#,
    ] {
        assert_eq!(parse_pane(raw), None, "array form must be dropped: {raw}");
    }
    for raw in NOT_AN_OBJECT_WITH_A_STRING_TYPE {
        assert_eq!(parse_pane(raw), None, "{raw}");
    }
}
```

The same for a terminal.

```rust
#[test]
fn terminal_drops_messages_that_are_not_objects_with_a_string_type() {
    // Positive control: the object forms of the same messages parse.
    assert_eq!(parse_terminal(r#"{"type":"ready"}"#), Some(TerminalMessage::Ready {}));
    assert_eq!(parse_terminal(r#"{"type":"resize","cols":80,"rows":24}"#), Some(TerminalMessage::Resize { cols: 80, rows: 24 }));
    assert_eq!(parse_terminal(r#"{"type":"input","data":"ls\n"}"#), Some(TerminalMessage::Input { data: "ls\n".into() }));
    assert_eq!(parse_terminal(r#"{"type":"paste","data":"x","bracketed":true}"#), Some(TerminalMessage::Paste { data: "x".into(), bracketed: true }));
    assert_eq!(parse_terminal(r#"{"type":"ack","bytes":5}"#), Some(TerminalMessage::Ack { bytes: 5 }));
    for raw in [r#"["ready"]"#, r#"["resize",80,24]"#, r#"["input","ls\n"]"#, r#"["paste","x",true]"#, r#"["ack",5]"#] {
        assert_eq!(parse_terminal(raw), None, "array form must be dropped: {raw}");
    }
    for raw in NOT_AN_OBJECT_WITH_A_STRING_TYPE {
        assert_eq!(parse_terminal(raw), None, "{raw}");
    }
}
```

## The state sent to the views

Each reason has its own sentence for the bar, and the sentence says why.
This fails if a reason's sentence is lost, or swapped with another's.

```rust
#[test]
fn each_reason_has_its_sentence() {
    use crate::viewer::Reason;
    assert_eq!(Reason::Unparseable.notice(), "Not a valid address");
    assert_eq!(Reason::Credentials.notice(), "Refused: address contains a username or password");
    assert_eq!(Reason::Script.notice(), "Refused: a typed address can't run a script");
    assert_eq!(Reason::PlainHttp.notice(), "Refused: plain HTTP is only allowed on your local network");
}
```

Each way an address the user asked for is refused has its heading and its
sentence on the error page (D141); the sentences are the ones the bar's
notice gave before. The address the page and the field keep is the URL
the text normalized to, for a refused address or a page's link, and the
text itself, trimmed, for text that isn't an address (an over-long URL
included). Markup in it is kept as text, for the page to set as text. This
fails if a heading or a sentence is lost or swapped, or the address isn't
the one the user gave.

```rust
#[test]
fn a_refusal_has_its_heading_address_and_reason() {
    use crate::viewer::Reason;
    let r = refusal("  hello  ", Refused::NotAnAddress);
    assert_eq!(r, Refusal {
        heading: "This isn't an address",
        address: "hello".into(),
        reason: "Not an address. Type a web address, such as example.com".into(),
    });
    let long = format!("example.com/{}", "a".repeat(MAX_URL));
    assert_eq!(refusal(&long, Refused::NotAnAddress).address, long, "an over-long URL: the text as given");
    let r = refusal("http://example.com", Refused::Policy(Reason::PlainHttp));
    assert_eq!(r, Refusal {
        heading: "This address was refused",
        address: "http://example.com/".into(),
        reason: "Refused: plain HTTP is only allowed on your local network".into(),
    });
    let r = refusal("javascript:alert('<b>')", Refused::Policy(Reason::Script));
    assert_eq!((r.heading, r.reason.as_str()), ("This address was refused", "Refused: a typed address can't run a script"));
    assert_eq!(r.address, "javascript:alert('<b>')");
    let r = refusal("file:///etc/passwd", Refused::FromPage);
    assert_eq!(r, Refusal {
        heading: "This link was refused",
        address: "file:///etc/passwd".into(),
        reason: "Refused: a page's link can't open a file, data or blob address here".into(),
    });
    for reason in [Reason::Unparseable, Reason::Credentials, Reason::Script, Reason::PlainHttp, Reason::NewDocument, Reason::PageSource] {
        assert_eq!(Refused::Policy(reason).reason(), reason.notice());
    }
}
```

A folder dropped on the launcher is refused only where the engine shows
no folder (M5 Q26): a `file:` URL of a folder on disk, with
`loads_folders` false. A file, a folder that isn't there, a web address,
and any folder where the engine shows folders, are not. Its refusal has
its own sentence (given in a notice). This fails if the platform's answer is
ignored, a file is taken for a folder, or a web address is looked up on
disk.

```rust
#[test]
fn a_folder_is_refused_only_where_the_engine_shows_none() {
    let dir = folder("q26");
    let file = dir.join("a file.txt");
    std::fs::write(&file, "x").unwrap();
    let dir_url = url::Url::from_directory_path(&dir).unwrap().to_string();
    let bare_dir_url = url::Url::from_file_path(&dir).unwrap().to_string();
    let file_url = url::Url::from_file_path(&file).unwrap().to_string();
    let gone_url = url::Url::from_file_path(dir.join("gone")).unwrap().to_string();
    assert!(refuses_folder(&dir_url, false), "{dir_url}");
    assert!(refuses_folder(&bare_dir_url, false), "{bare_dir_url}");
    assert!(!refuses_folder(&dir_url, true), "a folder where the engine shows folders");
    assert!(!refuses_folder(&file_url, false), "a file");
    assert!(!refuses_folder(&gone_url, false), "a folder that isn't there");
    assert!(!refuses_folder("https://example.com/", false), "a web address");
    assert!(!refuses_folder("not a url", false));
    assert_eq!(Refused::Folder.reason(), "This can't be opened here");
    std::fs::remove_dir_all(&dir).unwrap();
}
```

A failed load is told by the engine's own error (O7, D174): its domain and
code, as each engine reports them, decide the kind, and nothing else is
guessed. WebKitGTK's, as 2.52.6 reported them in O7's probe: a page the
block lists block is `WebKitPolicyError` 104, a bad certificate
`g-tls-error-quark` 2, a refused connection `g-io-error-quark` 39, an
unknown host `g-resolver-error-quark` 0 (not found) or 1 (no name server
to ask). WKWebView's, from Apple's and WebKit's headers (unprobed): 104 in
`WebKitErrorDomain`, `NSURLErrorDomain`'s certificate errors -1201 to
-1204, -1004 (can't connect), and -1003 and -1006 (no such host). The
failures each engine shows no page for, by its own rule (a cancelled load,
a load a policy decision ended, one a plug-in takes), show none here
either. Any other error is shown as the engine's own. This fails if a kind
is read from the wrong code, a cancelled load shows a page, or an error
nobody listed is dropped.

```rust
#[test]
fn a_failed_load_is_told_by_the_engines_own_error() {
    let told = [
        ("WebKitPolicyError", 104, Failure::Blocked),
        ("g-tls-error-quark", 2, Failure::BadCertificate),
        ("g-io-error-quark", 39, Failure::CantConnect),
        ("g-resolver-error-quark", 0, Failure::HostNotFound),
        ("g-resolver-error-quark", 1, Failure::HostNotFound),
        ("WebKitErrorDomain", 104, Failure::Blocked),
        ("NSURLErrorDomain", -1201, Failure::BadCertificate),
        ("NSURLErrorDomain", -1202, Failure::BadCertificate),
        ("NSURLErrorDomain", -1203, Failure::BadCertificate),
        ("NSURLErrorDomain", -1204, Failure::BadCertificate),
        ("NSURLErrorDomain", -1004, Failure::CantConnect),
        ("NSURLErrorDomain", -1003, Failure::HostNotFound),
        ("NSURLErrorDomain", -1006, Failure::HostNotFound),
    ];
    for (domain, code, kind) in told {
        assert_eq!(failure(domain, code, false), Some(kind), "{domain} {code}");
    }
    let no_page = [
        ("WebKitNetworkError", 302),
        ("WebKitPolicyError", 102),
        ("WebKitPluginError", 204),
        ("NSURLErrorDomain", -999),
        ("WebKitErrorDomain", 102),
        ("WebKitErrorDomain", 204),
    ];
    for (domain, code) in no_page {
        assert_eq!(failure(domain, code, false), None, "{domain} {code}");
    }
    let other = [
        ("WebKitNetworkError", 399),
        ("WebKitPolicyError", 103),
        ("g-tls-error-quark", 5),
        ("g-io-error-quark", 24),
        ("g-resolver-error-quark", 2),
        ("NSURLErrorDomain", -1001),
        ("NSURLErrorDomain", -1200),
        ("NSURLErrorDomain", -1205),
        ("NSURLErrorDomain", -1206),
        ("NSURLErrorDomain", -1009),
        ("WebKitErrorDomain", 101),
        ("SomeOtherDomain", 104),
        ("", 0),
    ];
    for (domain, code) in other {
        assert_eq!(failure(domain, code, false), Some(Failure::Other), "{domain} {code}");
    }
}
```

On macOS a certificate WebKit's network process refuses (self-signed,
expired) comes as `NSURLErrorSecureConnectionFailed`, -1200, the generic
TLS failure, not as one of the certificate codes (F10, the Mac session of
2026-11-22: self-signed.badssl.com and expired.badssl.com). What tells it
is the error itself: it carries the server's trust that failed, under
`NSURLErrorFailingURLPeerTrustErrorKey` (`peer_trust`). So -1200 with the
peer's trust is a bad certificate, and -1200 without it (a handshake that
failed before any certificate) is still `Other`. The certificate codes
are a bad certificate either way. The client certificate's codes (-1205,
rejected; -1206, required) are about the user's certificate, not the
site's, so they stay `Other` with or without the trust. Linux never
reports the peer's trust (its TLS code says it), and nothing else reads
it. This fails if a refused certificate on macOS shows the generic page,
or a TLS failure with no certificate is called a bad one.

```rust
#[test]
fn a_tls_failure_carrying_the_peers_trust_is_a_bad_certificate() {
    assert_eq!(failure("NSURLErrorDomain", -1200, true), Some(Failure::BadCertificate));
    assert_eq!(failure("NSURLErrorDomain", -1200, false), Some(Failure::Other));
    for code in -1204..=-1201 {
        assert_eq!(failure("NSURLErrorDomain", code, true), Some(Failure::BadCertificate), "{code}");
    }
    for code in [-1205, -1206, -1004, -1003] {
        assert_eq!(failure("NSURLErrorDomain", code, true), failure("NSURLErrorDomain", code, false), "{code}");
    }
    assert_eq!(failure("NSURLErrorDomain", -999, true), None);
    assert_eq!(failure("g-tls-error-quark", 5, true), Some(Failure::Other));
}
```

Each kind has its heading and its sentence on the error page; the address
is the one that failed, as WebKit gives it, made safe to show as a refused
address is. A failure of no kind of ours says what the engine said, made
safe the same way, or, if the engine said nothing, that the page couldn't
be loaded. This fails if a heading or a sentence is lost or swapped, the
engine's message is dropped or shown unsafely, or the address isn't the
one that failed.

```rust
#[test]
fn a_failed_loads_page_says_what_happened() {
    let page = |url: &str, kind, message: &str| load_refusal(url, kind, message);
    let said = "what the engine said";
    let cases = [
        (Failure::Blocked, "This page was blocked", "Blocked: the block lists block this page"),
        (Failure::BadCertificate, "This connection isn't private", "Refused: the site's certificate isn't valid"),
        (Failure::CantConnect, "This site can't be reached", "Couldn't connect to the server"),
        (Failure::HostNotFound, "This site can't be reached", "The site's server couldn't be found"),
        (Failure::Other, "This page couldn't be loaded", said),
    ];
    for (kind, heading, reason) in cases {
        assert_eq!(page("https://example.com/a?b=<c>", kind, said), Refusal {
            heading,
            address: "https://example.com/a?b=<c>".into(),
            reason: reason.into(),
        }, "{kind:?}");
    }
    let r = page("https://example.com/\u{202e}x", Failure::Other, "Error resolving \u{202e}moc.elpmaxe");
    assert_eq!(r.address, "https://example.com/%E2%80%AEx");
    assert_eq!(r.reason, "Error resolving %E2%80%AEmoc.elpmaxe");
    assert_eq!(page("https://example.com/", Failure::Other, "").reason, "The page couldn't be loaded");
    assert_eq!(page("https://example.com/", Failure::Other, " \n").reason, "The page couldn't be loaded");
}
```

The pill over an error page (`error_pill`) is titled with the host of the
error page's address, with its port when the address names one, and its
detail is the error page's heading, for each kind the error page shows:
each failed load's, the refused port's (the generic failure's), and each
refused address's. A default port is not written; an international name
reads in its ASCII form, as the pill's detail line gives a host; a
username and password are never part of it. An address with no host, or
a `file:` one, is the title whole, as the error page shows it, made safe
as it is there, and cut to a title's length. This fails if a kind's
detail isn't its heading, a port is lost or a default one added, the
title shows anything but the host for an address with one, or a long
address isn't cut.

```rust
#[test]
fn the_pill_over_an_error_page_names_its_host_and_kind() {
    let failed = |url: &str, kind| error_pill(&load_refusal(url, kind, "what the engine said"));
    let pill = |title: &str, detail: &str| ErrorPill { title: title.into(), detail: detail.into() };
    let cases = [
        (Failure::Blocked, "https://public.test:8443/ub-unlisted.html", "public.test:8443", "This page was blocked"),
        (Failure::BadCertificate, "https://bad.test:8443/lf-cert", "bad.test:8443", "This connection isn't private"),
        (Failure::CantConnect, "https://public.test:8444/lf-refused", "public.test:8444", "This site can't be reached"),
        (Failure::HostNotFound, "https://no-such-host.test/lf-host", "no-such-host.test", "This site can't be reached"),
        (Failure::Other, "http://localhost:9/", "localhost:9", "This page couldn't be loaded"),
        (Failure::Other, "https://example.com:443/a", "example.com", "This page couldn't be loaded"),
        (Failure::CantConnect, "http://[::1]:9/", "[::1]:9", "This site can't be reached"),
        (Failure::CantConnect, "https://b\u{fc}cher.example/", "xn--bcher-kva.example", "This site can't be reached"),
        (Failure::Other, "file:///home/me/gone.html", "file:///home/me/gone.html", "This page couldn't be loaded"),
    ];
    for (kind, url, title, detail) in cases {
        assert_eq!(failed(url, kind), pill(title, detail), "{kind:?} at {url}");
    }
    let refused = |input: &str, why| error_pill(&refusal(input, why));
    assert_eq!(refused("  hello world ", Refused::NotAnAddress), pill("hello world", "This isn't an address"));
    assert_eq!(refused("", Refused::NotAnAddress), pill("", "This isn't an address"));
    assert_eq!(
        refused("https://user:pw@bank.example/", Refused::Policy(crate::viewer::Reason::Credentials)),
        pill("bank.example", "This address was refused"),
    );
    assert_eq!(
        refused("http://example.com", Refused::Policy(crate::viewer::Reason::PlainHttp)),
        pill("example.com", "This address was refused"),
    );
    assert_eq!(refused("data:text/html,x", Refused::FromPage), pill("data:text/html,x", "This link was refused"));
    assert_eq!(refused("abc\u{202E}def", Refused::NotAnAddress).title, "abc%E2%80%AEdef");
    let long = "x".repeat(MAX_URL);
    assert_eq!(refused(&long, Refused::NotAnAddress).title.chars().count(), MAX_TITLE_CHARS);
}
```

While main keeps a page's error pill (`set_error`), the pane is sent the
pill's title and detail for that page, whatever its kind, and every
other page as it was; taking it off (the error page gone, by Back, a
Reload that loads or a new address) sends the page's own title and host
again, unchanged by the error page. Each answer says
whether the pane's state changed. The empty view's error page (the
empty id) and a page the rows don't have get no pill, and a page that
closes takes its pill with it. This fails if the page under an error
page shows its own title or host while it shows (one site's title
beside another's address), or if its own don't come back.

```rust
#[test]
fn a_page_under_an_error_page_shows_its_pill_until_it_goes() {
    let pills = |ui: &Ui| -> Vec<(String, String, String)> {
        ui.pane(|_| true).rows.iter().flat_map(|r| &r.pages).map(|p| (p.id.clone(), p.title.clone(), p.detail.clone())).collect()
    };
    let mut ui = Ui::new(three(), String::new());
    assert!(ui.rows.set_url("a1", "https://bank.example/"));
    assert!(ui.rows.set_title("a1", "Bank"));
    let before = pills(&ui);
    let own = before.iter().find(|p| p.0 == "a1").cloned().expect("a1 is sent");
    assert_eq!((own.1.as_str(), own.2.as_str()), ("Bank", "bank.example"));
    let error = error_pill(&load_refusal("https://evil.example:8443/", Failure::CantConnect, ""));
    assert!(ui.set_error("a1", Some(error.clone())), "the error page's pill changes the state");
    for p in pills(&ui) {
        let want = if p.0 == "a1" {
            ("a1".to_string(), "evil.example:8443".to_string(), "This site can't be reached".to_string())
        } else {
            before.iter().find(|b| b.0 == p.0).cloned().expect("the same pages")
        };
        assert_eq!(p, want, "{}", want.0);
    }
    assert!(!ui.set_error("a1", Some(error.clone())), "the same pill again changes nothing");
    assert!(ui.rows.set_title("a1", "Bank again"), "the page under it may change");
    assert_eq!(pills(&ui).iter().find(|p| p.0 == "a1").map(|p| p.1.clone()).as_deref(), Some("evil.example:8443"));
    assert!(ui.set_error("a1", None), "the error page gone changes the state");
    assert_eq!(pills(&ui).iter().find(|p| p.0 == "a1").cloned(), Some((
        "a1".to_string(), "Bank again".to_string(), "bank.example".to_string(),
    )), "its own title and host come back");
    assert!(!ui.set_error("a1", None), "none again changes nothing");

    assert!(!ui.set_error("", Some(error.clone())), "the empty view's error page has no pill");
    assert!(!ui.set_error("nowhere", Some(error.clone())), "nor a page the rows don't have");
    assert!(ui.set_error("b1", Some(error.clone())));
    assert!(ui.rows.close("b1"));
    assert!(pills(&ui).iter().all(|p| p.0 != "b1"), "a closed page's pill is sent with no row");

    let mut ui = Ui::new(sample(), String::new());
    let refused = error_pill(&refusal("hello", Refused::NotAnAddress));
    assert!(ui.set_error("p1", Some(refused)), "over a terminal too");
    let p1 = ui.pane(|_| true).rows.iter().flat_map(|r| r.pages.clone()).find(|p| p.id == "p1").expect("p1 is sent");
    assert_eq!((p1.title.as_str(), p1.detail.as_str()), ("hello", "This isn't an address"));
}
```

The one decision for every way an address comes from the user (M5 Q26):
`address_only` is what the launcher's drop, the bar's drop and an
address typed all go through, the last of those through `user_address`
(`main.md`). Where the engine shows no
folder, a folder is refused as one, whether it comes as a folder's
`file:` URL with or without its closing slash, typed by hand with
`file://`, or as a package (a folder named like `Some.app`, which Finder
shows as one file); a file beside it, a web address and a `file:`
address that isn't there go through, as the same URL a typed address
would make. Where the engine shows folders, the folder goes through too.
Text with a space is a search from the address field (D215) and is still
refused as an address only (`address_only`). An address the policy
refuses keeps the policy's reason. This fails if one form of a folder's
address is judged differently from another, if the platform's answer is
ignored, or if `user_address` drops the address or policy checks.

```rust
#[test]
fn every_way_in_takes_one_folder_decision() {
    let dir = folder("q26-routes");
    let package = dir.join("Some.app");
    std::fs::create_dir_all(package.join("Contents")).unwrap();
    let file = dir.join("a file.txt");
    std::fs::write(&file, "x").unwrap();
    let dir_url = url::Url::from_directory_path(&dir).unwrap().to_string();
    let bare_dir_url = url::Url::from_file_path(&dir).unwrap().to_string();
    let typed_dir = format!("file://{}", dir.display());
    let package_url = url::Url::from_directory_path(&package).unwrap().to_string();
    let file_url = url::Url::from_file_path(&file).unwrap().to_string();
    let gone_url = url::Url::from_file_path(dir.join("gone")).unwrap().to_string();
    for folder in [&dir_url, &bare_dir_url, &typed_dir, &package_url] {
        assert_eq!(user_address(folder, false, false), Err(Refused::Folder), "{folder}");
        assert_eq!(user_address(folder, true, false), Ok(normalize_input(folder).unwrap()), "{folder}, shown where folders are");
        assert_eq!(user_address(&format!("  {folder}  "), false, false), Err(Refused::Folder), "{folder}, typed with spaces");
    }
    for taken in [&file_url, &gone_url, "https://example.com/", "example.com"] {
        assert_eq!(user_address(taken, false, false), Ok(normalize_input(taken).unwrap()), "{taken}");
    }
    assert_eq!(address_only("not an address at all", false), Err(Refused::NotAnAddress));
    assert_eq!(
        user_address("not an address at all", false, false),
        Ok("https://search.brave.com/search?q=not%20an%20address%20at%20all".to_string())
    );
    assert_eq!(user_address("", false, false), Err(Refused::NotAnAddress));
    assert_eq!(user_address(&format!("{dir_url}{}", "a".repeat(MAX_URL)), false, false), Err(Refused::NotAnAddress));
    assert_eq!(user_address("javascript:alert(1)", false, false), Err(Refused::Policy(crate::viewer::Reason::Script)));
    assert_eq!(user_address("http://example.com/", false, false), Err(Refused::Policy(crate::viewer::Reason::PlainHttp)));
    std::fs::remove_dir_all(&dir).unwrap();
}
```

Text from a refusal reaches the field and our error page with its control
characters and bidi formatting characters escaped as a URL writes them
(percent-encoded UTF-8, as the URL parser escapes them in a path), so
nothing in it can reorder or hide what the field or the page shows: a
right-to-left override (U+202E) can't make `moc.elgoog` read as
`google.com`. Other text is kept as typed. Typed text that isn't an address
is the user's own and stays in the field (M5 T9 round 2, Q40's provisional
default). This fails if a control or bidi character is let through, or
other text changed.

```rust
#[test]
fn a_refusal_escapes_control_and_bidi_characters() {
    let r = refusal("abc\u{202E}def", Refused::NotAnAddress);
    assert_eq!(r.address, "abc%E2%80%AEdef");
    let r = refusal("a\u{7}b\u{200F}c\u{2066}d\u{061C}e\u{85}f", Refused::NotAnAddress);
    assert_eq!(r.address, "a%07b%E2%80%8Fc%E2%81%A6d%D8%9Ce%C2%85f");
    let r = refusal("ex\u{e4}mple \u{1F600} (verified)", Refused::NotAnAddress);
    assert_eq!(r.address, "ex\u{e4}mple \u{1F600} (verified)", "other text as typed");
    let r = refusal("javascript:alert('\u{202E}')", Refused::Policy(crate::viewer::Reason::Script));
    assert!(!r.address.contains('\u{202E}'), "{}", r.address);
}
```

## The UI's state

These tests check `Ui`: the split the layout keeps and resets, the
divider's drag, and the state sent to the bar and the pane. Each starts
from the navigator's sample, with the pane closed.

```rust
fn sample_ui() -> Ui {
    Ui::new(sample(), String::new())
}
```

### The layout and the divider

M5 part 2's T0b rewrote these for rows of three (D177) before the code:
they expect an arrangement to give the shown pages' rectangles in order as
`pages`, and the dividers between them as `dividers`, and
`drag_divider(window_width, divider, x)` to name the divider dragged, 0
being the leftmost.

`placed` is a page's or a divider's rectangle in the content area of a
1200 by 800 window with the pane closed: from x, so wide.

```rust
fn placed(x: u32, width: u32) -> Rect {
    Rect { x, y: BAR_HEIGHT, width, height: 800 - BAR_HEIGHT }
}
```

With nothing selected there are no views; a single row has one and no
divider; a pair has two, 50/50, with a divider between; a row of three has
three in equal shares, with a divider between each two neighbours (D177).
The views tile the area, with no pixel lost. This fails if the layout
arranges a row of none or one page as a split, or a row of three as
anything but three equal shares.

```rust
#[test]
fn the_layout_arranges_what_is_shown() {
    let mut ui = sample_ui();
    let a = ui.layout(1200, 800);
    assert!(a.pages.is_empty() && a.dividers.is_empty(), "{a:?}");
    ui.rows.select("r3");
    let a = ui.layout(1200, 800);
    assert_eq!((a.pages, a.dividers), (vec![a.area], vec![]));
    ui.rows.select("r2");
    let a = ui.layout(1200, 800);
    assert_eq!(a.pages, [placed(0, 597), placed(603, 597)]);
    assert_eq!(a.dividers, [placed(597, DIVIDER_WIDTH)]);

    let mut ui = Ui::new(three(), String::new());
    ui.rows.select("t1");
    let a = ui.layout(1200, 800);
    assert_eq!(a.pages, [placed(0, 396), placed(402, 396), placed(804, 396)]);
    assert_eq!(a.dividers, [placed(396, DIVIDER_WIDTH), placed(798, DIVIDER_WIDTH)]);
}
```

In a row of three at widths that don't divide by three, the shares differ
by a pixel at most and still tile the area, at every width from the
minimum to a wide window, with the pane open and closed. This fails if a
pixel is lost or overlapped, or the shares drift apart.

```rust
#[test]
fn three_equal_shares_tile_at_every_width() {
    for pane_open in [false, true] {
        for w in MIN_WIDTH..=2000 {
            let mut ui = Ui::new(three(), String::new());
            if pane_open {
                ui.toggle_pane();
            }
            ui.rows.select("t1");
            let a = ui.layout(w, 800);
            assert_eq!((a.pages.len(), a.dividers.len()), (3, 2), "w {w}");
            let mut x = a.area.x;
            for (i, p) in a.pages.iter().enumerate() {
                assert_eq!((p.x, p.y, p.height), (x, a.area.y, a.area.height), "w {w}, page {i}");
                x += p.width;
                if let Some(d) = a.dividers.get(i) {
                    assert_eq!((d.x, d.width), (x, DIVIDER_WIDTH), "w {w}, divider {i}");
                    x += DIVIDER_WIDTH;
                }
            }
            assert_eq!(x, a.area.x + a.area.width, "w {w}: the views tile the area");
            let widths: Vec<u32> = a.pages.iter().map(|p| p.width).collect();
            assert!(widths.iter().max().unwrap() - widths.iter().min().unwrap() <= 1, "w {w}: {widths:?}");
        }
    }
}
```

A drag of a pair's divider moves the split, and says so; the same position
again moves nothing. A single row has no divider, so a drag while one is
shown moves nothing, and a pair shown then is split 50/50. The split is
the pair's own (`Row::dividers`): kept while the pair is shown, and kept
too when another row is selected in between, since the file keeps it over
a restart (M6). This fails if a drag reports wrongly, a single row takes
a split, or the pair's split is lost when another row is shown.

```rust
#[test]
fn the_divider_moves_the_split_until_what_is_shown_changes() {
    let mut ui = sample_ui();
    ui.rows.select("r3");
    ui.layout(1200, 800);
    assert!(!ui.drag_divider(1200, 0, 400.0), "a single row has no divider");
    ui.rows.select("r2");
    let half = ui.layout(1200, 800);
    assert_eq!(half.pages, [placed(0, 597), placed(603, 597)], "a split set on a single row is reset when a pair shows");
    assert!(ui.drag_divider(1200, 0, 400.0));
    assert!(!ui.drag_divider(1200, 0, 400.0), "the same position");
    let dragged = ui.layout(1200, 800);
    assert_eq!(dragged.pages, [placed(0, 397), placed(403, 797)], "the divider centred on the pointer");
    assert_eq!(ui.layout(1200, 800), dragged, "kept while the pair is shown");
    ui.rows.select("r3");
    ui.layout(1200, 800);
    ui.rows.select("r2");
    assert_eq!(ui.layout(1200, 800), dragged, "kept after another row");
    assert_ne!(dragged, half);
}
```

In a row of three, a drag of one divider moves only that divider, centred
on the pointer: the two pages beside it change width, and the third page
and the other divider stay where they are. Each page keeps at least
`MIN_PAGE_WIDTH`, so a drag past a neighbour's minimum stops there. The
shares are the row's own: kept while the row stays shown and when another
row was selected in between, and equal again once the row's pages change
(a page joined, left, or moved within it). This fails if a drag moves the
wrong divider, moves both, squeezes a page below the minimum, loses the
shares on a change of row, or keeps them for pages they weren't dragged
for.

```rust
#[test]
fn a_divider_of_three_moves_only_its_neighbours() {
    let mut ui = Ui::new(three(), String::new());
    ui.rows.select("t1");
    let equal = ui.layout(1200, 800);
    assert!(ui.drag_divider(1200, 1, 900.0));
    let a = ui.layout(1200, 800);
    assert_eq!(a.pages, [placed(0, 396), placed(402, 495), placed(903, 297)], "divider 1 to x 900");
    assert_eq!(a.dividers, [placed(396, DIVIDER_WIDTH), placed(897, DIVIDER_WIDTH)]);
    assert!(ui.drag_divider(1200, 0, 300.0));
    let a = ui.layout(1200, 800);
    assert_eq!(a.pages, [placed(0, 297), placed(303, 594), placed(903, 297)], "then divider 0 to x 300");
    assert_eq!(ui.layout(1200, 800), a, "kept while the row is shown");

    // Past the neighbours' minimum widths.
    assert!(ui.drag_divider(1200, 1, 1190.0));
    let a = ui.layout(1200, 800);
    assert_eq!(a.pages[2].width, MIN_PAGE_WIDTH, "{a:?}");
    assert_eq!(a.pages[0], placed(0, 297), "{a:?}");
    assert!(ui.drag_divider(1200, 0, 1190.0));
    let a = ui.layout(1200, 800);
    assert_eq!(a.pages[1].width, MIN_PAGE_WIDTH, "{a:?}");
    assert_eq!(a.pages[2].width, MIN_PAGE_WIDTH, "{a:?}");
    assert!(ui.drag_divider(1200, 0, 0.0));
    assert_eq!(ui.layout(1200, 800).pages[0].width, MIN_PAGE_WIDTH);

    // Kept: another row, then this one again.
    let kept = ui.layout(1200, 800);
    ui.rows.select("t2");
    ui.layout(1200, 800);
    ui.rows.select("t1");
    assert_eq!(ui.layout(1200, 800), kept, "kept after another row");

    // Reset: the row's pages change.
    assert!(ui.drag_divider(1200, 1, 900.0));
    assert!(ui.rows.move_page("a3", "t1", 0));
    assert_eq!(ui.layout(1200, 800).pages, equal.pages, "reset once the row's pages are reordered");
    assert!(ui.drag_divider(1200, 0, 300.0));
    assert!(ui.rows.move_out("a1", 1));
    let a = ui.layout(1200, 800);
    assert_eq!(a.pages, [placed(0, 597), placed(603, 597)], "a page left: two equal shares");
}
```

### The active viewer's outline (D176)

The active viewer has a grey outline, `OUTLINE_WIDTH` (2) pixels, around
its place: the focused page's rectangle in the arrangement, whichever
place of a row of one, two or three that is. It is one grey, chosen from
the background of what it outlines (the Human, T1 round 2): dark grey
(`OUTLINE_ON_LIGHT`) on a light background, light grey
(`OUTLINE_ON_DARK`) on a dark one. Main gives the background: for a web
page the colour the engine reports, for the terminal its own dark ground
(`TERMINAL_BACKGROUND`). With nothing selected there is no outline. This
fails if the outline is on another place than the focused page's, stays
on the first place after the focus moved, is drawn with nothing shown,
or takes its grey from anything but the background it is given.

```rust
#[test]
fn the_outline_is_around_the_active_place() {
    assert_eq!(OUTLINE_WIDTH, 2);
    let white = [255, 255, 255];
    let mut ui = Ui::new(three(), String::new());
    let a = ui.layout(1200, 800);
    assert_eq!(ui.outline(&a, white), None, "nothing selected");
    ui.rows.select("t1");
    for at in [0, 2, 1] {
        ui.rows.click(at);
        let a = ui.layout(1200, 800);
        assert_eq!(ui.outline(&a, white), Some(Outline { rect: a.pages[at], grey: OUTLINE_ON_LIGHT }), "place {at}");
        assert_eq!(ui.outline(&a, [0, 0, 0]), Some(Outline { rect: a.pages[at], grey: OUTLINE_ON_DARK }), "place {at}, dark");
    }
    let mut ui = sample_ui();
    ui.rows.select("r1");
    let a = ui.layout(1200, 800);
    assert_eq!(ui.outline(&a, TERMINAL_BACKGROUND), Some(Outline { rect: a.area, grey: OUTLINE_ON_DARK }), "a terminal");
}
```

The grey goes by the background's relative luminance (sRGB, as WCAG
reckons it): at or above `LIGHT_FROM` (0.2, about a mid grey's) the
background is light and the outline dark grey, below it light grey. The
two greys are far apart, and each far from the ground it is drawn on:
white, black, a mid grey on each side of the line, our terminal's dark
ground, a saturated blue (dark: little luminance) and yellow (light).
This fails if the threshold is moved off the middle, the luminance
ignores the eye's weighting of green over blue, or a grey is chosen that
vanishes on its ground.

```rust
#[test]
fn the_outlines_grey_is_chosen_from_the_background() {
    assert!((..=0.4).contains(&OUTLINE_ON_LIGHT) && (0.75..).contains(&OUTLINE_ON_DARK));
    let cases: [([u8; 3], f64); 8] = [
        ([255, 255, 255], OUTLINE_ON_LIGHT),
        ([0, 0, 0], OUTLINE_ON_DARK),
        ([140, 140, 140], OUTLINE_ON_LIGHT),
        ([100, 100, 100], OUTLINE_ON_DARK),
        (TERMINAL_BACKGROUND, OUTLINE_ON_DARK),
        ([0, 0, 255], OUTLINE_ON_DARK),
        ([255, 255, 0], OUTLINE_ON_LIGHT),
        ([0, 160, 0], OUTLINE_ON_LIGHT),
    ];
    for (bg, grey) in cases {
        assert_eq!(outline_grey(bg), grey, "{bg:?}: luminance {}", luminance(bg));
    }
    assert!((luminance([255, 255, 255]) - 1.0).abs() < 1e-9 && luminance([0, 0, 0]) == 0.0);
}
```

A page's background as main takes it (`page_background`), from what the
page's own script answers (`wrapper/linux.md`, "A view's background"):
its root's or body's background colour painted to one pixel, with its
alpha, and whether the page asks for a dark scheme. An opaque colour is
taken as it is; a partly transparent one is laid over what is under it,
weighted by its alpha; a transparent page shows what is under it. Under
it is the view's own background, or, for a page whose `color-scheme` is
dark, the engine's dark ground (`DARK_CANVAS`). This fails if a partial
alpha is ignored or taken as opaque, a transparent page is taken as
black, or a dark-scheme page with no background of its own is taken as
light.

```rust
#[test]
fn a_pages_background_is_composited_over_what_is_under_it() {
    let white = [255, 255, 255];
    assert_eq!(page_background(Some([10, 20, 30, 255]), false, white), [10, 20, 30], "opaque");
    assert_eq!(page_background(Some([0, 0, 0, 128]), false, white), [127, 127, 127], "half black over white");
    assert_eq!(page_background(Some([0, 0, 0, 0]), false, white), white, "transparent: the view's");
    assert_eq!(page_background(None, false, white), white, "no answer: the view's");
    assert_eq!(page_background(None, true, white), DARK_CANVAS, "transparent, dark scheme");
    assert_eq!(page_background(Some([255, 255, 255, 51]), true, white), [75, 75, 75], "a fifth white over the dark ground");
    assert_eq!(outline_grey(page_background(None, true, white)), OUTLINE_ON_DARK);
}
```

The outline, the pane's mark and the bar's kind all follow the focus, the
one place the navigator keeps (D38, D176), through every operation that
moves it: a click on a view, a pill's click, a row selected, a page
joining, reordered, leaving, closed, and a launcher turned terminal.
After each, the outline is on the focused page's place, the pane marks
that page alone, and the bar shows a terminal exactly when it is one.
This fails if any of the three is worked out from something other than
the focus, and so parts from the others after some operation.

```rust
#[test]
fn the_outline_the_pane_and_the_bar_follow_the_focus() {
    let mut ui = Ui::new(three(), String::new());
    let launcher = ui.rows.new_launcher();
    type Op = Box<dyn Fn(&mut Ui)>;
    let launcher_page = launcher.clone();
    let ops: Vec<(&str, Op)> = vec![
        ("select t1", Box::new(|ui| assert!(ui.rows.select("t1")))),
        ("click 2", Box::new(|ui| ui.rows.click(2))),
        ("pill a2", Box::new(|ui| assert!(ui.rows.select_page("t1", "a2")))),
        ("select t3", Box::new(|ui| assert!(ui.rows.select("t3")))),
        ("click 1", Box::new(|ui| ui.rows.click(1))),
        ("join b1 into t3", Box::new(|ui| assert!(ui.rows.move_page("b1", "t3", 0)))),
        ("reorder c2 first", Box::new(|ui| assert!(ui.rows.move_page("c2", "t3", 0)))),
        ("close the focused", Box::new(|ui| {
            let f = ui.rows.focused_page().unwrap().id.clone();
            assert!(ui.rows.close(&f));
        })),
        ("c1 leaves", Box::new(|ui| assert!(ui.rows.move_out("c1", 0)))),
        ("pill the launcher", Box::new(move |ui| {
            let row = ui.rows.rows().iter().find(|r| r.pages.iter().any(|p| p.id == launcher_page)).unwrap().id.clone();
            assert!(ui.rows.select_page(&row, &launcher_page));
        })),
        ("a terminal", Box::new(|ui| drop(ui.rows.new_terminal()))),
        ("pill a3", Box::new(|ui| assert!(ui.rows.select_page("t1", "a3")))),
    ];
    for (name, op) in ops {
        op(&mut ui);
        let a = ui.layout(1200, 800);
        let focused = ui.rows.focused_page().cloned().expect("a page is focused");
        let at = ui.rows.shown().iter().position(|id| *id == focused.id).expect("the focused page is shown");
        let outline = ui.outline(&a, [255, 255, 255]).expect("an outline");
        assert_eq!(outline.rect, a.pages[at], "{name}: the outline");
        let marked: Vec<String> =
            ui.pane(|_| false).rows.iter().flat_map(|r| r.pages.clone()).filter(|p| p.active).map(|p| p.id).collect();
        assert_eq!(marked, std::slice::from_ref(&focused.id), "{name}: the pane's mark");
        let bar = ui.bar(BarPage::default(), false, true).expect("a forced state is always sent");
        assert_eq!(bar.terminal, focused.kind == Kind::Terminal, "{name}: the bar's kind");
    }
}
```

### What the viewers show during a drag

The rows of `three()` with a row selected and a place focused, as a press
leaves them (S3), the drop kept as a drag's preview (S4).

```rust
fn previewing(row: &str, at: usize, drop: PaneMessage) -> Ui {
    let mut ui = Ui::new(three(), String::new());
    assert!(ui.rows.select(row));
    ui.rows.click(at);
    assert!(ui.preview_drop(Some(drop)), "control: the preview is kept");
    ui
}
```

While a drag previews its drop, the viewers show what the drop makes,
by the navigator's own rules (D179), and the rows themselves stay as they
are: a lone page joining a row shows that row with the page in its place
(S4's example, a row becoming a pair, and here a pair becoming a row of
three); a page joining from a row of several, or going out of one into
a new row, leaves its own row selected, shown without it; a page
reordered shows its row in the new order, focused on it; a row, a lone
page's row or a section moved shows the same row. In each case the drop
then made on the rows shows exactly what was previewed. This fails if the
preview changes the rows, shows anything but what the drop then shows, or
a page or focus the navigator's rules wouldn't give.

```rust
#[test]
fn a_preview_shows_what_its_drop_makes() {
    let ids = |v: &[&str]| v.iter().map(|s| s.to_string()).collect::<Vec<_>>();
    let move_page = |page: &str, row: &str, at| PaneMessage::MovePage { page: page.into(), row: row.into(), at };
    let move_out = |page: &str, at| PaneMessage::MoveOutTo { page: page.into(), section: None, at };
    let cases = vec![
        ("a lone page joins a single row: a pair", "t2", 0, move_page("b1", "t3", 1), ids(&["c1", "b1", "c2"]), "b1"),
        ("a lone page joins at the start", "t2", 0, move_page("b1", "t3", 0), ids(&["b1", "c1", "c2"]), "b1"),
        ("a lone page in a section joins a pair", "t4", 0, move_page("d1", "t3", 2), ids(&["c1", "c2", "d1"]), "d1"),
        ("a page of a pair joins another row: its row stays", "t3", 1, move_page("c2", "t2", 0), ids(&["c1"]), "c1"),
        ("a page of three goes out to a new row: its row stays", "t1", 0, move_out("a1", 4), ids(&["a2", "a3"]), "a2"),
        ("a page reordered in its row", "t1", 0, move_page("a1", "t1", 2), ids(&["a2", "a3", "a1"]), "a1"),
        ("a pair's page reordered", "t3", 0, move_page("c1", "t3", 1), ids(&["c2", "c1"]), "c1"),
        ("a lone page's row moved", "t2", 0, move_out("b1", 0), ids(&["b1"]), "b1"),
        ("a row moved by its grip", "t3", 1, PaneMessage::MoveTo { row: "t3".into(), section: Some("s2".into()), at: 1 }, ids(&["c1", "c2"]), "c2"),
        ("a section moved", "t4", 0, PaneMessage::MoveSection { list: SectionList::Open, section: "s2".into(), at: 0 }, ids(&["d1"]), "d1"),
    ];
    for (name, row, at, drop, shown, focus) in cases {
        let mut ui = previewing(row, at, drop.clone());
        let before = (shape(&ui.rows), ui.rows.shown(), focused(&ui.rows));
        let (seen, focused_seen) = ui.on_screen();
        assert_eq!(seen, shown, "{name}: shown");
        assert_eq!(focused_seen.as_deref(), Some(focus), "{name}: focused");
        assert_eq!((shape(&ui.rows), ui.rows.shown(), focused(&ui.rows)), before, "{name}: the rows are unchanged");
        assert!(ui.end_drag(), "{name}: the drag ends");
        assert!(ui.rows.apply_drop(&drop), "{name}: the drop applies");
        assert_eq!((ui.rows.shown(), focused(&ui.rows)), (seen, focused_seen), "{name}: the drop shows what was previewed");
    }
}
```

A preview is a trial: a new row it would make takes no id from the
navigator, so the drop then makes the same new row, and the preview
nothing that outlives it. This fails if previewing a page out of a row
spends one of the navigator's ids.

```rust
#[test]
fn a_preview_takes_no_id() {
    let mut ui = previewing("t1", 0, PaneMessage::MoveOutTo { page: "a1".into(), section: None, at: 4 });
    for _ in 0..3 {
        assert!(ui.previewed().is_some());
        let _ = ui.layout(1200, 800);
    }
    let next = ui.rows.ids().take();
    assert_eq!(next, three().ids().take(), "the next id is the one a navigator never previewed gives");
}
```

A drag's state: `preview_drop` begins a drag, or changes the drop it
shows, saying whether what is shown may have changed; a drag showing
none, a message that is no drop, or a drop that no longer applies (a page
gone since) shows the rows as they are, the drag still going on (so the
keyboard is kept and nothing built); `end_drag` ends it, saying whether
one was going on, once. This fails if a preview outlives its drag, if a
select or a close could be kept as one, if a drag showing nothing weren't
a drag, or if ending one twice said so twice (main would build twice).

```rust
#[test]
fn a_drag_shows_its_drop_until_it_ends() {
    let mut ui = Ui::new(three(), String::new());
    assert!(ui.rows.select("t3"));
    let rows = (ui.rows.shown(), focused(&ui.rows));
    assert_eq!(ui.on_screen(), rows, "no drag");
    assert!(!ui.dragging() && !ui.end_drag(), "no drag to end");
    assert!(ui.preview_drop(None), "a drag begins, showing no drop");
    assert!(ui.dragging() && ui.previewed().is_none());
    assert_eq!(ui.on_screen(), rows, "a drag showing no drop shows the rows");
    assert!(!ui.preview_drop(None), "still none: nothing changes");
    assert!(!ui.preview_drop(Some(PaneMessage::Close { page: "c1".into() })), "a close is no drop");
    assert!(!ui.preview_drop(Some(PaneMessage::Select { row: "t2".into(), page: None })), "a select is no drop");
    assert!(!ui.preview_drop(Some(PaneMessage::EndPress {})), "an end-press is no drop");
    let drop = PaneMessage::MovePage { page: "b1".into(), row: "t3".into(), at: 0 };
    assert!(ui.preview_drop(Some(drop.clone())));
    assert_eq!(ui.on_screen().0, ["b1", "c1", "c2"].map(String::from).to_vec());
    assert!(!ui.preview_drop(Some(drop.clone())), "the same drop again changes nothing");
    assert!(ui.preview_drop(None), "back where it began (or outside the pane): the rows");
    assert_eq!(ui.on_screen(), rows);
    assert!(ui.preview_drop(Some(drop)));
    assert!(ui.rows.close("b1"));
    assert_eq!(ui.on_screen(), rows, "a drop of a page gone since shows the rows");
    assert!(ui.previewed().is_none() && ui.dragging());
    assert!(ui.end_drag(), "the drag ends");
    assert!(!ui.dragging() && !ui.end_drag(), "once");
    assert_eq!(ui.on_screen(), rows);
}
```

A press counts as a drag (S3, S4): from `begin_press` the keyboard is
kept and nothing built (`dragging`), with no drop shown, until it ends.
Main ending one on its own (`end_drag_here`) tells the pane once, in the
next state it takes (`take_drag_ended`); ending none tells it nothing,
and a drag the pane ended itself (`end_drag`) isn't told back. This
fails if a press weren't a drag, or the pane were told of an end twice,
of one that didn't happen, or of its own.

```rust
#[test]
fn main_ends_a_press_or_a_drag_and_says_so_once() {
    let mut ui = Ui::new(three(), String::new());
    assert!(ui.rows.select("t2"));
    assert!(!ui.end_drag_here() && !ui.take_drag_ended(), "nothing to end");
    ui.begin_press();
    assert!(ui.dragging() && ui.previewed().is_none(), "a press is a drag showing no drop");
    assert!(ui.end_drag_here());
    assert!(!ui.dragging());
    assert!(ui.take_drag_ended(), "the pane is told");
    assert!(!ui.take_drag_ended(), "once");
    assert!(!ui.pane(|_| false).ended, "the state built says nothing by itself (main sets it as it sends)");
    assert!(ui.preview_drop(Some(PaneMessage::MoveOutTo { page: "b1".into(), section: None, at: 0 })));
    assert!(ui.end_drag(), "the pane ends it");
    assert!(!ui.take_drag_ended(), "the pane isn't told of its own end");
}
```

An `end-press` names nothing. This fails if it takes a field, or if
the pane couldn't send it.

```rust
#[test]
fn an_end_press_names_nothing() {
    assert_eq!(parse_pane(r#"{"type":"end-press"}"#), Some(PaneMessage::EndPress {}));
    assert_eq!(parse_pane(r#"{"type":"end-press","row":"e2"}"#), None);
    assert!(!PaneMessage::EndPress {}.is_drop());
}
```

The layout and the outline follow the preview: a single page shown, its
row becoming a pair in the preview, is laid out as the pair, at even
shares, the outline on the page that would be focused. This fails if the
layout or the outline read the rows as they are during a preview.

```rust
#[test]
fn the_layout_and_the_outline_follow_the_preview() {
    let mut ui = previewing("t2", 0, PaneMessage::MovePage { page: "b1".into(), row: "t3".into(), at: 2 });
    let a = ui.layout(1200, 800);
    assert_eq!(a.pages.len(), 3, "t3 with b1 in it: three places");
    assert_eq!(a.dividers.len(), 2);
    let outline = ui.outline(&a, [255, 255, 255]).expect("an outline");
    assert_eq!(outline.rect, a.pages[2], "on b1, at its place");
    assert!(ui.end_drag());
    let a = ui.layout(1200, 800);
    assert_eq!(a.pages.len(), 1, "t2 alone again");
    assert_eq!(ui.outline(&a, [255, 255, 255]).expect("an outline").rect, a.pages[0]);
}
```

A placeholder card goes in the place of each shown page with no view,
in order, and nowhere else; it shows the page's title and the line under
it as its pill does, and nothing for a page the rows don't hold. This
fails if a card would cover a running page, miss a page without a view,
or show other text than the pill's.

```rust
#[test]
fn cards_go_where_pages_have_no_view() {
    let r = |x| Rect { x, y: 0, width: 10, height: 10 };
    let shown = ["a1".to_string(), "a2".to_string(), "a3".to_string()];
    let places = [r(0), r(20), r(40)];
    assert_eq!(card_places(&shown, &places, |id| id == "a2"), vec![("a2".to_string(), r(20))]);
    assert_eq!(card_places(&shown, &places, |id| id != "a2"), vec![("a1".to_string(), r(0)), ("a3".to_string(), r(40))]);
    assert_eq!(card_places(&shown, &places, |_| false), vec![]);
    assert_eq!(card_places(&[], &[], |_| true), vec![]);
    let mut items = three_items();
    items.push(loose(row_with("e9", vec![
        Page { id: "e7".into(), title: "zsh".into(), url: String::new(), kind: Kind::Terminal, zoom: None },
        Page { id: "e8".into(), title: String::new(), url: String::new(), kind: Kind::Launcher, zoom: None },
    ])));
    let mut ui = Ui::new(Navigator::from_items(items), String::new());
    assert!(ui.rows.set_title("b1", "Bright"));
    assert_eq!(ui.card("b1"), Some(Card { title: "Bright".into(), detail: "b1.example".into() }));
    assert_eq!(ui.card("nope"), None);
    assert_eq!(ui.card("e7"), Some(Card { title: "zsh".into(), detail: "Terminal".into() }));
    assert_eq!(ui.card("e8"), Some(Card { title: "New".into(), detail: "Launcher".into() }));
    let pill = ui.pane(|_| false).rows.into_iter().flat_map(|r| r.pages).find(|p| p.id == "e7").unwrap();
    assert_eq!((pill.title, pill.detail), ("zsh".to_string(), "Terminal".to_string()), "the pill's text");
}
```

A lane added from Favorites is previewed as that lane (D218): the viewers
show its pages, which have no views, so their cards show the titles and,
as the pills' lines do, the hosts, or "Local file" (the Human,
2026-12-04). The rows themselves stay on the lane that was selected, so
the release does not load the new one. This fails if the preview shows
the old lane, selects the new one in the rows, or a card shows a full
address.

```rust
#[test]
fn an_added_lane_is_previewed_as_unloaded_cards() {
    let mut ui = Ui::new(three(), String::new());
    assert!(ui.rows.select("t2"));
    let before = (shape(&ui.rows), ui.rows.selected().map(str::to_string));
    let drop = PaneMessage::AddLane {
        urls: vec!["https://a.example/path?q=1".into(), "file:///home/u/b.html".into()],
        titles: vec!["A".into(), "B".into()],
        section: None,
        at: 0,
    };
    assert!(ui.preview_drop(Some(drop)));
    let (shown, focus) = ui.on_screen();
    assert_eq!(shown.len(), 2, "the new lane's two pages");
    assert_eq!(focus.as_deref(), Some(shown[0].as_str()));
    assert_eq!(ui.card(&shown[0]), Some(Card { title: "A".into(), detail: "a.example".into() }));
    assert_eq!(ui.card(&shown[1]), Some(Card { title: "B".into(), detail: "Local file".into() }));
    assert_eq!((shape(&ui.rows), ui.rows.selected().map(str::to_string)), before, "the rows stay");
    assert!(ui.rows.rows().iter().all(|r| r.pages.iter().all(|p| p.url != "https://a.example/path?q=1")));
}
```

A card may only say it is ready. This fails if it could send anything else.

```rust
#[test]
fn a_card_only_says_it_is_ready() {
    assert_eq!(parse_card(r#"{"type":"ready"}"#), Some(CardMessage::Ready {}));
    for raw in [r#"{"type":"ready","x":1}"#, r#"{"type":"select","row":"e2"}"#, r#"["ready"]"#, r#"{"type":"close"}"#] {
        assert_eq!(parse_card(raw), None, "{raw}");
    }
}
```

### The bar's state

`bar_of` is the bar's state with `selected` selected (or nothing) and the
page as given, from a fresh `Ui`, so nothing was sent before.

The shield's words say what a click does, and, while any member of the
trust switch is fixed in Settings, that some are, naming the switch
rather than blocking (which a fixed member may not do); with every
member following they are as before. Each of the four is checked
word for word. The bar's state carries them from
the UI's settings, and a fix sends the bar a new state. This fails if
the shield claims blocking or the switch's whole say while a member is
fixed, or a fix doesn't reach the bar.

```rust
#[test]
fn the_shield_says_when_a_member_is_fixed() {
    assert_eq!(shield_label(false, false), "Blocking: click to trust the web");
    assert_eq!(shield_label(true, false), "Trusted: click to block again");
    assert_eq!(shield_label(false, true), "Untrusted: click to trust the web. Some trust settings are fixed in Settings");
    assert_eq!(
        shield_label(true, true),
        "Trusted: click to stop trusting the web. Some trust settings are fixed in Settings"
    );
    let mut ui = sample_ui();
    let first = ui.bar(BarPage::default(), false, false).expect("the first state is sent");
    assert_eq!(first.shield, shield_label(false, false));
    for member in MEMBERS {
        for link in [Link::Safer, Link::Looser] {
            ui.set_settings(Settings { trust: TrustLinks::default().with(member, link), ..ui.settings.clone() });
            let fixed = ui.bar(BarPage::default(), true, false).expect("a fix is a new state");
            assert_eq!((fixed.shield, fixed.trusted), (shield_label(true, true), true), "{member:?} {link:?}");
            ui.set_settings(Settings { trust: TrustLinks::default(), ..ui.settings.clone() });
            let back = ui.bar(BarPage::default(), true, false).expect("following again is a new state");
            assert_eq!(back.shield, shield_label(true, false));
        }
    }
}
```

```rust
fn bar_of(selected: Option<&str>, page: BarPage) -> ChromeState {
    let mut ui = sample_ui();
    if let Some(r) = selected {
        assert!(ui.rows.select(r));
    }
    ui.bar(page, false, false).expect("the first state is sent")
}
```

The empty page is the launcher (D118), and the navigator says which page
is the launcher by its kind alone (`Page::is_launcher`; UB-P1, as the
Human ruled it on 2026-11-19: a launcher is a page with no address, not
the converse). A focused launcher is the empty page whatever the view
reports, since a launcher has no web view and main gives the bar the
default page for it. A web page is never the empty page: not one with an
address that main has no running view for (it couldn't be built, or is
between ending and reloading on a trust flip, D154), so main gives the bar
the default page; and not a page another page opened with no address
(`window.open()`, which WebKitGTK hands over with an empty URL), which is a
web page with an empty address until its first commit, whatever its view
reports. A terminal is not the empty page either; `terminal` says so.
Nothing selected is, with `nothing_shown` too, since the empty view shows
the launcher (D54 as the Human ruled it on 2026-11-24). This fails if
`empty_page` is worked out from the view's state instead of the
navigator's (the old five terms made `r4` with the default page the empty
page), from a page having no address (then the born page is the
launcher), if a terminal counts as the launcher, or if the empty view
doesn't.

```rust
#[test]
fn the_empty_page_is_the_launcher() {
    let s = bar_of(Some("r4"), BarPage::default());
    assert!(!s.empty_page && !s.terminal && !s.nothing_shown, "a web page with an address, no view: {s:?}");
    let launcher = |page| {
        let mut ui = sample_ui();
        ui.rows.new_launcher();
        ui.bar(page, false, false).expect("the first state is sent")
    };
    let views = || {
        [
            BarPage::default(),
            BarPage { url: "https://a.example/".into(), ..BarPage::default() },
            BarPage { loading: true, ..BarPage::default() },
        ]
    };
    let s = launcher(BarPage::default());
    assert!(s.empty_page && !s.terminal && !s.nothing_shown, "the launcher: {s:?}");
    for page in views() {
        assert!(launcher(page).empty_page, "the launcher, whatever the view reports");
    }
    for page in views() {
        let mut ui = sample_ui();
        let id = ui.rows.ids().take();
        assert!(ui.rows.open_after("e1", id.clone(), ""));
        assert_eq!(ui.rows.focused_page().map(|p| p.id.clone()), Some(id));
        let s = ui.bar(page, false, false).expect("the first state is sent");
        assert!(!s.empty_page && !s.terminal && !s.nothing_shown, "a page opened with no address: {s:?}");
    }
    let s = bar_of(Some("r4"), BarPage { url: "https://p2.example/".into(), ..BarPage::default() });
    assert!(!s.empty_page, "a web page with an address, running: {s:?}");
    let s = bar_of(Some("r1"), BarPage::default());
    assert!(!s.empty_page && s.terminal && !s.nothing_shown, "a terminal: {s:?}");
    let s = bar_of(None, BarPage::default());
    assert!(s.empty_page && !s.terminal && s.nothing_shown, "nothing selected, the empty view's launcher: {s:?}");
}
```

While the error page shows (D141), the bar's state is the refused
address and nothing of the page under it: not the launcher's, a
terminal's or the empty view's, whatever is focused, and `refused` says
so. This fails if the field asks for an address, shows the terminal's
hint or the empty view's, while the error page shows.

```rust
#[test]
fn the_error_page_state_holds_the_refused_address() {
    let refused = || BarPage { url: "hello".into(), can_go_back: true, refused: true, ..BarPage::default() };
    for selected in [Some("r1"), Some("r4"), None] {
        let s = bar_of(selected, refused());
        assert!(s.refused && s.url == "hello" && s.can_go_back && !s.can_go_forward && !s.loading, "{s:?}");
        assert!(!s.empty_page && !s.terminal && !s.nothing_shown, "{selected:?}: {s:?}");
        assert_eq!(s.bell.count, 0, "no notice anywhere: {s:?}");
    }
    let mut ui = sample_ui();
    ui.rows.new_launcher();
    let s = ui.bar(refused(), false, false).expect("the first state is sent");
    assert!(s.refused && !s.empty_page, "over the launcher: {s:?}");
    assert!(!bar_of(Some("r4"), BarPage::default()).refused);
}
```

A failed load's error page (O7 round 1, D174) can retry: its state says
so (`can_reload`), and Back is possible only where something was there
before (`can_go_back` as main gives it). A refused address's error page
can't reload, and no page's state but an error page's says it can. This
fails if `can_reload` is lost on the way to the bar, or set where it
wasn't given.

```rust
#[test]
fn a_failed_loads_error_page_state_can_reload() {
    let failed = BarPage { url: "https://example.com/".into(), refused: true, can_reload: true, ..BarPage::default() };
    let s = bar_of(Some("r1"), failed);
    assert!(s.refused && s.can_reload && !s.can_go_back, "{s:?}");
    let refused = BarPage { url: "hello".into(), can_go_back: true, refused: true, ..BarPage::default() };
    assert!(!bar_of(Some("r1"), refused).can_reload);
    assert!(!bar_of(Some("r4"), BarPage { url: "https://p2.example/".into(), ..BarPage::default() }).can_reload);
}
```

The bar's Home button (D169) can
be pressed while there is an active viewer that isn't home already: a
web page (running or not), a terminal, either half of a pair, and an
error page over any of them, the launcher included (Home replaces what is under it, and over the
launcher clears the error page back to it). It is
greyed on the launcher with no error page over it, which is home while home is the launcher
(`home_address`), and with nothing selected, where there is no viewer to
turn into home. Buttons never appear or disappear (D121): greyed, it is
still there. This fails if `can_go_home` is set on the launcher or the
empty view, or not set for any other viewer.

```rust
#[test]
fn the_bar_can_go_home_from_any_viewer_but_home() {
    let page = BarPage { url: "https://p2.example/".into(), ..BarPage::default() };
    assert!(bar_of(Some("r4"), page).can_go_home, "a web page");
    assert!(bar_of(Some("r4"), BarPage::default()).can_go_home, "a web page with no view");
    assert!(bar_of(Some("r1"), BarPage::default()).can_go_home, "a terminal");
    let mut ui = sample_ui();
    assert!(ui.rows.select_page("r2", "e2"));
    assert!(ui.bar(BarPage::default(), false, false).unwrap().can_go_home, "a pair's second half");
    let refused = BarPage { url: "hello".into(), refused: true, ..BarPage::default() };
    assert!(bar_of(Some("r4"), refused).can_go_home, "an error page over a web page");
    assert!(!bar_of(None, BarPage::default()).can_go_home, "nothing selected");
    let mut ui = sample_ui();
    ui.rows.new_launcher();
    let s = ui.bar(BarPage::default(), false, false).unwrap();
    assert!(s.empty_page && !s.can_go_home, "the launcher is home: {s:?}");
    let refused = BarPage { url: "hello".into(), refused: true, ..BarPage::default() };
    let s = ui.bar(refused, false, false).unwrap();
    assert!(s.can_go_home, "an error page over the launcher isn't home: {s:?}");
}
```

The bar's Home button and the menus' Home item (D180: the Mac's menu bar,
Linux's ☰ menu) are enabled in the same places, both answered by one rule
(`Ui::can_go_home`): for each active viewer, with and without an error
page over it, and with home the launcher and an address (D169), the item
is enabled exactly when the button is, and the Keyboard Shortcuts
window's launcher group lists Home, since Home can act there. This fails
if the two disagree anywhere, the launcher while home is an address
among them.

```rust
#[test]
fn the_bar_and_the_menu_agree_on_home() {
    let refused = || BarPage { url: "hello".into(), refused: true, ..BarPage::default() };
    let web = || BarPage { url: "https://p2.example/".into(), ..BarPage::default() };
    // What it is, the page selected (row, page), whether New's launcher is
    // made, the bar's page, and whether Home applies.
    type Case = (&'static str, Option<(&'static str, &'static str)>, bool, fn() -> BarPage, bool);
    let cases: [Case; 9] = [
        ("nothing selected", None, false, BarPage::default, false),
        ("the empty view's error page", None, false, refused, false),
        ("a web page", Some(("r4", "p2")), false, web, true),
        ("an error page over a web page", Some(("r4", "p2")), false, refused, true),
        ("a terminal", Some(("r1", "p1")), false, BarPage::default, true),
        ("a pair's second half", Some(("r2", "e2")), false, web, true),
        ("a pair's first half", Some(("r2", "e1")), false, web, true),
        ("the launcher", None, true, BarPage::default, false),
        ("an error page over the launcher", None, true, refused, true),
    ];
    for home in ["", "https://example.com/"] {
        for (what, select, launcher, page, want) in cases {
            // With an address as home, Home opens it on the launcher too.
            let want = want || !home.is_empty() && launcher;
            let mut ui = sample_ui();
            ui.set_settings(Settings { home: home.into(), ..Settings::default() });
            if let Some((row, id)) = select {
                assert!(ui.rows.select_page(row, id), "{what}");
            }
            if launcher {
                ui.rows.new_launcher();
            }
            let bar = ui.bar(page(), false, false).expect("the first state is sent").can_go_home;
            let mac = items(&ui, System::Mac)[&Command::Home].enabled;
            let linux = ui.menu_applies(System::Linux, Command::Home);
            assert_eq!((bar, mac, linux), (want, want, want), "{what}, home {home:?}: the bar's Home, the Mac's item, Linux's");
        }
    }
    for system in [System::Linux, System::Mac] {
        assert!(shortcuts(system, false).viewers[1].keys.iter().any(|k| k.command == Command::Home), "{system:?}: the launcher's keys list Home");
    }
}
```

The bar's field shows the active viewer's kind (D176): a page's address,
or for a terminal "Terminal" and its folder, which main gives in the
`BarPage` as it does a page's address (`folder`). The folder reaches the
bar only for a terminal: a web page, the launcher, the empty view and an
error page over a terminal show none, whatever main gives. This fails if
a terminal's folder is lost on the way, or shown for another kind.

```rust
#[test]
fn the_bar_shows_a_terminals_folder_and_no_other_kinds() {
    let with = |url: &str| BarPage { url: url.into(), folder: "~/src".into(), ..BarPage::default() };
    let s = bar_of(Some("r1"), with(""));
    assert!(s.terminal && s.folder == "~/src", "a terminal: {s:?}");
    for (selected, url) in [(Some("r4"), "https://p2.example/"), (None, "")] {
        let s = bar_of(selected, with(url));
        assert!(!s.terminal && s.folder.is_empty(), "{selected:?}: {s:?}");
    }
    let mut ui = sample_ui();
    ui.rows.new_launcher();
    let s = ui.bar(with(""), false, false).expect("the first state is sent");
    assert!(s.empty_page && s.folder.is_empty(), "the launcher: {s:?}");
    let s = bar_of(Some("r1"), BarPage { refused: true, ..with("hello") });
    assert!(s.refused && !s.terminal && s.folder.is_empty(), "an error page over a terminal: {s:?}");
}
```

The bar's kind icon goes by the active viewer's kind: a web page's, a
terminal's (`terminal`) or the launcher's (`empty_page`), never two of
them, so the bar's page needs no other field to choose it. This fails if
a launcher's state could also read as a terminal's, or a web page's as
either.

```rust
#[test]
fn the_bar_tells_the_three_kinds_apart() {
    let kinds = |s: &ChromeState| (s.terminal, s.empty_page);
    assert_eq!(kinds(&bar_of(Some("r1"), BarPage::default())), (true, false), "a terminal");
    assert_eq!(kinds(&bar_of(Some("r4"), BarPage { url: "https://p2.example/".into(), ..BarPage::default() })), (false, false));
    let mut ui = sample_ui();
    ui.rows.new_launcher();
    assert_eq!(kinds(&ui.bar(BarPage::default(), false, false).unwrap()), (false, true), "the launcher");
}
```

A terminal's folder is shown as shells show it: the home folder as `~`,
a folder under it from `~/`, and any other folder as it is; a folder
whose name only starts as the home's does is not under it. This fails if
the home is shown in full, or a sibling of it is taken for it.

```rust
#[test]
fn a_folder_is_shown_from_home() {
    use std::path::Path;
    let home = Some(Path::new("/home/u"));
    assert_eq!(folder_shown(Path::new("/home/u"), home), "~");
    assert_eq!(folder_shown(Path::new("/home/u/src/mako"), home), "~/src/mako");
    assert_eq!(folder_shown(Path::new("/home/u2"), home), "/home/u2");
    assert_eq!(folder_shown(Path::new("/tmp"), home), "/tmp");
    assert_eq!(folder_shown(Path::new("/"), None), "/");
}
```

A state the same as the last one sent isn't sent again, unless main
forces it (the bar's page loaded again, or a notice just came). A changed
state is sent. This fails if an unchanged state is sent, or a new or
forced one isn't.

```rust
#[test]
fn the_bar_is_sent_a_state_only_when_it_changed_or_is_forced() {
    let mut ui = sample_ui();
    assert!(ui.bar(BarPage::default(), false, false).is_some(), "the first");
    assert!(ui.bar(BarPage::default(), false, false).is_none(), "the same again");
    assert!(ui.bar(BarPage::default(), false, true).is_some(), "forced");
    assert!(ui.bar(BarPage::default(), false, true).is_some(), "forced again");
    ui.rows.set_pane(true);
    assert!(ui.bar(BarPage::default(), false, false).is_some_and(|s| s.pane_open), "changed");
}
```

### The notices

The kinds (the Human, 2026-12-04): today's, each with its title (the
collapsed line), its details, its actions, and whether it is
acknowledge-only. Trust at launch needs an answer, Trust now or
Settings, as ruled; every other kind (the bar's old text notices) is
acknowledge-only. This fails if a kind's words or actions drift from
what the pane is meant to show, or an answer-needed kind could be
acknowledged.

```rust
#[test]
fn the_notice_kinds_read_as_ruled() {
    let k = NoticeKind::TrustAtLaunch;
    assert_eq!((k.title(), k.detail().as_str()), ("Started untrusted", "Your trust-at-launch setting couldn't be read, so Mako started untrusted."));
    assert_eq!(k.actions(), &[NoticeAction::TrustNow, NoticeAction::Settings]);
    assert!(!k.acknowledge_only() && k.has_condition());
    assert_eq!((k.label(NoticeAction::TrustNow).as_str(), k.label(NoticeAction::Settings).as_str()), ("Trust now", "Settings"));
    let refused = NoticeKind::Refused(Refused::Policy(crate::viewer::Reason::PlainHttp));
    assert_eq!(refused.title(), "This address was refused");
    assert_eq!(refused.detail(), "Refused: plain HTTP is only allowed on your local network");
    let not = NoticeKind::Refused(Refused::NotAnAddress);
    assert_eq!((not.title(), not.detail()), ("This isn't an address", Refused::NotAnAddress.reason().to_string()));
    let shell = NoticeKind::ShellEnded("The shell ended with an error (exit status 3).".into());
    assert_eq!((shell.title(), shell.detail().as_str()), ("A shell ended with an error", "The shell ended with an error (exit status 3)."));
    let unopened = NoticeKind::PageNotOpened { page: "e1".into(), name: "example.com".into() };
    assert_eq!(unopened.detail(), "example.com couldn't be opened. Select its lane to try again.");
    let named = |title: &str, url: &str| page_name(&Page { id: "e1".into(), title: title.into(), url: url.into(), kind: Kind::Page, zoom: None });
    assert_eq!(named("Example", "https://example.com/a"), "Example", "its title");
    assert_eq!(named("", "https://example.com/a"), "example.com", "with none, its host");
    assert_eq!(named("", "file:///home/u/a.html"), "Local file");
    let unshown = NoticeKind::ErrorPageUnshown { heading: "This link was refused", reason: "why".into() };
    assert_eq!((unshown.title(), unshown.detail().as_str()), ("This link was refused", "why"));
    for k in [refused, not, shell, unopened, unshown] {
        assert!(k.acknowledge_only() && k.actions().is_empty(), "{k:?}");
    }
}
```

A page whose document has no title is titled, if it is a local file, by
the file's name, inert (B3: a JSON file shown as text read "Local
file"); a web page, or an address that isn't a file's, gets none, and
its pill keeps its host.

```rust
#[test]
fn an_untitled_local_file_is_titled_by_its_name() {
    assert_eq!(untitled_title("file:///home/u/tables/people.json"), "people.json");
    assert_eq!(untitled_title("file:///home/u/notes%20a.txt"), "notes a.txt", "percent-decoded, as the path is");
    assert_eq!(untitled_title("file:///home/u/a%E2%80%AEb.txt"), "a⟨U+202E⟩b.txt", "a name's controls show inert");
    assert_eq!(untitled_title("https://example.com/people.json"), "", "a web page gets none");
    assert_eq!(untitled_title("file:///"), "", "no file name");
    assert_eq!(untitled_title("not an address"), "");
}
```

A notice stays until it is answered, acknowledged, or its condition no
longer holds; there is no timer. Trust at launch holds while the switch
is untrusted and At launch unread: a flip by any means (the conditions
say trusted) or At launch set (no longer unread) takes it away, and
nothing else does. A page not opened holds while that page is in the
navigator without a view, whichever lane is shown (the Human,
2026-12-04), so another page's view, or another lane's selection,
doesn't take it away; its page opening or being closed does. An
acknowledge-only kind without a condition never goes by itself. A kind
with a condition is one at a time, a page's one per page: adding it
again while it is open adds nothing. This fails if a notice outlives its
condition, goes while it still holds, or a state's notice is doubled.

```rust
#[test]
fn a_notice_goes_when_its_condition_ends() {
    let not_opened = |page: &str, name: &str| NoticeKind::PageNotOpened { page: page.into(), name: name.into() };
    let unread = NoticeConditions {
        trusted: false,
        launch_unread: true,
        unopened: vec!["e1".into(), "e2".into()],
        passwords_open: false,
        missing: vec![],
        asks: vec![],
    };
    let mut n = Notices::default();
    let tal = n.add(NoticeKind::TrustAtLaunch, "10:00".into()).expect("added");
    let page = n.add(not_opened("e1", "a.test"), "10:01".into()).expect("added");
    let other = n.add(not_opened("e2", "b.test"), "10:01".into()).expect("another page's is its own");
    let shell = n.add(NoticeKind::ShellEnded("x".into()), "10:02".into()).expect("added");
    assert_eq!(n.add(NoticeKind::TrustAtLaunch, "10:03".into()), None, "one at a time");
    assert_eq!(n.add(not_opened("e1", "A title since"), "10:03".into()), None, "one per page");
    assert_eq!(n.add(NoticeKind::ShellEnded("x".into()), "10:03".into()), Some(shell), "an event's notice can come twice: merged");
    let again = n.add(NoticeKind::ShellEnded("y".into()), "10:03".into()).expect("another text is another notice");
    assert_eq!(n.prune(&unread), Vec::<u64>::new(), "every condition holds");
    assert_eq!(n.prune(&NoticeConditions { trusted: true, ..unread.clone() }), vec![tal], "a flip to trusted");
    let tal2 = n.add(NoticeKind::TrustAtLaunch, "10:04".into()).expect("gone, so it can come again");
    assert_eq!(n.prune(&NoticeConditions { launch_unread: false, ..unread.clone() }), vec![tal2], "At launch set");
    assert_eq!(n.prune(&NoticeConditions { unopened: vec!["e2".into()], ..unread.clone() }), vec![page], "e1 opened (or closed)");
    assert_eq!(n.prune(&NoticeConditions { unopened: vec![], ..unread }), vec![other], "e2 too");
    assert_eq!(n.prune(&NoticeConditions::default()), Vec::<u64>::new(), "an event's notice has no condition");
    assert_eq!(n.sorted().iter().map(|x| x.id).collect::<Vec<_>>(), vec![again, shell]);
    assert_eq!(n.get(shell).map(|x| x.count), Some(2));
}
```

A password typed in an address and refused at the member's safer form
gives a notice whose one answer is Settings (`PasswordRefused`, the
Human, 2026-12-04, b1): not acknowledge-only, one open at a time, and
gone once the member's looser form is in force (`passwords_open`: a flip
while it follows the switch, or Always open), or once Settings is taken.
This fails if it has no Settings action, can be acknowledged away
unanswered, piles up, or stays once a password would open.

```rust
#[test]
fn a_refused_password_offers_settings_until_it_would_open() {
    let kind = NoticeKind::PasswordRefused;
    assert_eq!(kind.actions(), &[NoticeAction::Settings]);
    assert!(!kind.acknowledge_only() && kind.has_condition());
    let safer = NoticeConditions::default();
    let looser = NoticeConditions { passwords_open: true, ..NoticeConditions::default() };
    let mut n = Notices::default();
    let id = n.add(kind.clone(), "21:00".into()).expect("added");
    assert_eq!(n.add(kind.clone(), "21:01".into()), None, "one open at a time");
    assert!(!n.acknowledge(id) && n.acknowledge_all() == 0, "answered, not acknowledged");
    assert_eq!(n.prune(&safer), Vec::<u64>::new(), "still refused");
    assert_eq!(n.prune(&looser), vec![id], "a password would open now");
    let id = n.add(kind, "21:02".into()).unwrap();
    assert_eq!(n.act(id, NoticeAction::Settings), Some(NoticeAction::Settings));
    assert_eq!(n.count(), 0, "Settings answers it");
}
```

A notice's Settings opens the window at the tab its setting lives on
(the coordinator's ruling, 2026-12-05): At launch and Passwords in
addresses are both on Trust. `settings_tab` matches every kind with no
wildcard, so a new kind must choose; here one of each kind is listed,
the list checked to hold every kind (`which`, again with no wildcard),
and each kind with a Settings answer is checked against the tab it
should name. The state the page is sent names the tab as the page reads
it, `general` or `trust`, or none (null), when the page keeps its own.
This fails if a notice's Settings would open at a tab without its
setting, a kind with a Settings answer isn't checked here, or the tab's
words aren't the page's.

```rust
#[test]
fn a_notices_settings_names_the_tab_its_setting_is_on() {
    let every = [
        NoticeKind::TrustAtLaunch,
        NoticeKind::PageNotOpened { page: "e1".into(), name: "a".into() },
        NoticeKind::Refused(Refused::NotAnAddress),
        NoticeKind::ShellEnded("x".into()),
        NoticeKind::ErrorPageUnshown { heading: "h", reason: "r".into() },
        NoticeKind::PasswordRefused,
        NoticeKind::SignInSent { site: "s".into(), name: "n".into() },
        NoticeKind::ShellFellBack { shell: "/x".into(), why: "isn't there".into(), fallback: "/bin/sh".into() },
        NoticeKind::SettingMissing(Missing::TrustAtLaunch),
        NoticeKind::FileLinkAsk { page: "e1".into(), seq: 1, site: "s".into(), shown: "f".into() },
        NoticeKind::TableNotSorted("t".into()),
        NoticeKind::TableNotFiltered("t".into()),
        NoticeKind::DownloadNotAllowed("Downloads".into()),
        NoticeKind::DownloadUnanswered("Downloads".into()),
        NoticeKind::SourceNotShown(SourceMissing::TooLarge),
        NoticeKind::FileNotOpened("a.md".into()),
    ];
    let which = |k: &NoticeKind| match k {
        NoticeKind::TrustAtLaunch => 0,
        NoticeKind::PageNotOpened { .. } => 1,
        NoticeKind::Refused(_) => 2,
        NoticeKind::ShellEnded(_) => 3,
        NoticeKind::ErrorPageUnshown { .. } => 4,
        NoticeKind::PasswordRefused => 5,
        NoticeKind::SignInSent { .. } => 6,
        NoticeKind::ShellFellBack { .. } => 7,
        NoticeKind::SettingMissing(_) => 8,
        NoticeKind::FileLinkAsk { .. } => 9,
        NoticeKind::TableNotSorted(_) => 10,
        NoticeKind::TableNotFiltered(_) => 11,
        NoticeKind::DownloadNotAllowed(_) => 12,
        NoticeKind::DownloadUnanswered(_) => 13,
        NoticeKind::SourceNotShown(_) => 14,
        NoticeKind::FileNotOpened(_) => 15,
    };
    assert_eq!(every.iter().map(which).collect::<Vec<_>>(), (0..16).collect::<Vec<_>>(), "one of each kind");
    let mut checked = 0;
    for kind in every.iter().filter(|k| k.actions().contains(&NoticeAction::Settings)) {
        let want = match kind {
            NoticeKind::TrustAtLaunch => SettingsTab::Trust,
            NoticeKind::PasswordRefused => SettingsTab::Trust,
            other => panic!("{other:?} has a Settings answer: say which tab its setting is on"),
        };
        assert_eq!(kind.settings_tab(), want, "{kind:?}");
        checked += 1;
    }
    assert_eq!(checked, 2, "control: both kinds with a Settings answer were checked");
    assert_eq!(serde_json::to_value([Some(SettingsTab::General), Some(SettingsTab::Trust), None]).unwrap(), serde_json::json!(["general", "trust", null]));
    let page = include_str!("../assets/chrome/settings.html");
    for tab in ["general", "trust"] {
        assert!(page.contains(&format!(r#"id="tab-{tab}""#)), "the page has the {tab} tab Rust names");
    }
}
```

The tab a notice's Settings asks for reaches the page whether or not it
is ready (`SettingsTabAsk`): asked before it is, it is sent as the
window opens and again, once, with the state sent when the page says it
is ready; an opening from the menu in between asks for none, and closing
the window drops the ask. Once the page is ready the tab goes with the
opening's state only. This fails if a notice's Settings clicked before
the page is ready loses its tab, or a tab is sent again after it was
taken.

```rust
#[test]
fn a_notices_tab_waits_for_the_settings_page() {
    let mut ask = SettingsTabAsk::default();
    assert_eq!(ask.open(Some(SettingsTab::Trust)), Some(SettingsTab::Trust), "sent as it opens");
    assert_eq!(ask.ready(), Some(SettingsTab::Trust), "and again once the page is ready");
    assert_eq!(ask.ready(), None, "once");
    assert_eq!(ask.open(Some(SettingsTab::Trust)), Some(SettingsTab::Trust));
    assert_eq!(ask.ready(), None, "the page ready, the opening's state was enough");

    let mut ask = SettingsTabAsk::default();
    ask.open(Some(SettingsTab::Trust));
    assert_eq!(ask.open(None), None, "the menu's opening asks for no tab");
    assert_eq!(ask.ready(), None, "and the notice's is no longer asked for");

    let mut ask = SettingsTabAsk::default();
    ask.open(Some(SettingsTab::Trust));
    ask.close();
    assert_eq!(ask.ready(), None, "closed before the page was ready: back at General");
}
```

Identical notices merge into one with a count (the Human, 2026-12-04):
the same kind, text and subject counts the open one up, moves it to the
newest place and gives it the new time, keeping its id; anything that
differs (another kind, another text) is a notice of its own. The pane is
sent the count. Acknowledging a merged notice removes it whatever its
count, and the next one like it starts again at 1, with a new id. A page
refused a thousand times makes one notice. A kind with a condition is
not counted: it tells of a state, which is open once. This fails if
identical notices pile up, differing ones merge, a merged one keeps its
old place or time, or a count outlives its notice.

```rust
#[test]
fn identical_notices_merge_into_one_with_a_count() {
    let plain = NoticeKind::Refused(Refused::Policy(crate::viewer::Reason::PlainHttp));
    let mut n = Notices::default();
    let a = n.add(plain.clone(), "10:00".into()).unwrap();
    let b = n.add(NoticeKind::Refused(Refused::NotAnAddress), "10:01".into()).unwrap();
    let c = n.add(NoticeKind::Refused(Refused::Policy(crate::viewer::Reason::Script)), "10:02".into()).unwrap();
    assert_eq!(n.add(plain.clone(), "10:03".into()), Some(a), "merged into the open one");
    let ids = |n: &Notices| n.sorted().iter().map(|x| x.id).collect::<Vec<_>>();
    assert_eq!(ids(&n), vec![a, c, b], "moved to the newest place");
    assert_eq!(n.latest().map(|x| x.id), Some(a));
    let state = n.state();
    assert_eq!((state.items[0].count, state.items[0].when.as_str()), (2, "10:03"), "counted, its time the last");
    assert_eq!((state.items[1].count, state.items[2].count), (1, 1));
    for _ in 0..1000 {
        n.add(plain.clone(), "10:04".into());
    }
    assert_eq!((n.count(), n.get(a).map(|x| x.count)), (3, Some(1002)), "a page can add one notice, not a list");
    n.set_newest_first(false);
    assert_eq!(ids(&n), vec![b, c, a], "oldest first, by the last coming");
    assert!(n.acknowledge(a), "acknowledged whatever its count");
    assert_eq!(n.get(a), None);
    let d = n.add(plain, "10:05".into()).unwrap();
    assert!(d > c && n.get(d).map(|x| x.count) == Some(1), "the next one is new");
    assert_eq!(n.add(NoticeKind::TrustAtLaunch, "10:06".into()).and_then(|id| n.get(id)).map(|x| x.count), Some(1));
    assert_eq!(n.add(NoticeKind::TrustAtLaunch, "10:07".into()), None, "a state's notice is not counted");
    assert_eq!(n.acknowledge_all(), 3);
    assert_eq!(n.count(), 1);
}
```

The Markdown viewer's and the grid's refusals (W4, W6) are notices like
every other refusal, and merge by the same rule: a Markdown page's
refused link (`MarkdownLink`), a web page's refused link to a Markdown
file (`PageMarkdownLink`) and its refused link to a table file
(`PageTableLink`) share their title with a page's refused `file:` link
(`FromPage`), "This link was refused", but not their text, so each
merges only with itself. Each is acknowledge-only. This fails if two
refusals with one title but different text merge, or a Markdown or table
refusal repeated piles up.

```rust
#[test]
fn viewer_refusals_merge_by_kind_and_text() {
    let kinds = [
        Refused::MarkdownLink(LinkWhy::OutsideFolder),
        Refused::PageMarkdownLink(LinkWhy::Missing),
        Refused::PageTableLink(LinkWhy::NewWindow),
        Refused::FromPage,
    ]
    .map(NoticeKind::Refused);
    let mut n = Notices::default();
    let ids: Vec<u64> = kinds.iter().map(|k| n.add(k.clone(), "11:00".into()).unwrap()).collect();
    assert_eq!(kinds.iter().map(|k| k.title()).collect::<std::collections::HashSet<_>>().len(), 1, "one title");
    assert_eq!(kinds.iter().map(|k| k.detail()).collect::<std::collections::HashSet<_>>().len(), 4, "four texts");
    assert!(kinds.iter().all(|k| k.acknowledge_only()));
    for (k, &id) in kinds.iter().zip(&ids) {
        assert_eq!(n.add(k.clone(), "11:01".into()), Some(id), "merged with itself: {k:?}");
    }
    assert_eq!(n.count(), 4, "and with nothing else");
    assert!(ids.iter().all(|&id| n.get(id).map(|x| x.count) == Some(2)));
}
```

A refused link to a viewer's file says why, in a short sentence that is
true of the case that made it (the review of 297d6ff: the sentences
named the page's folder after a clicked link came to open a file
anywhere). Each cause the viewer's refusal can carry reads as itself,
and a Markdown page's refusals of no particular cause name what does
open from there, tables included. This fails if a sentence names a
folder rule a local page no longer has, or two causes read alike.

```rust
#[test]
fn a_refused_viewer_link_says_why() {
    use crate::viewer::markdown::Refusal as R;
    let page = |why| Refused::PageMarkdownLink(why).reason();
    assert_eq!(page(LinkWhy::NewWindow), "This file can't open in a new window");
    assert_eq!(page(LinkWhy::Missing), "This file isn't there, or can't be read");
    assert_eq!(page(LinkWhy::OtherKind), "This file's name leads to a file of another kind");
    assert_eq!(page(LinkWhy::Moved), "This file's name now leads to another file");
    assert_eq!(page(LinkWhy::Other), "This file can't be opened from here");
    for why in [LinkWhy::NewWindow, LinkWhy::Missing, LinkWhy::OtherKind, LinkWhy::Moved, LinkWhy::Other] {
        assert_eq!(Refused::PageTableLink(why).reason(), page(why), "a table's reads as a Markdown file's");
    }
    let md = |why| Refused::MarkdownLink(why).reason();
    assert_eq!(md(LinkWhy::OutsideFolder), "This file can't be opened from here", "no folder rule for Markdown files now");
    assert_eq!(md(LinkWhy::Other), "Only Markdown files, table files and web pages open from here");
    assert_eq!(md(LinkWhy::OtherKind), md(LinkWhy::Other));
    assert_eq!(md(LinkWhy::Moved), page(LinkWhy::Moved));
    assert_eq!(Refused::PageFileLink(LinkWhy::OutsideFolder).reason(), "Only Markdown and table files open from outside this page's folder");
    assert_eq!(Refused::PageFileLink(LinkWhy::OutsideFolder).heading(), "This link was refused");
    assert_eq!(Refused::PageFileLink(LinkWhy::Moved).reason(), page(LinkWhy::Moved));
    assert_eq!(Refused::PageFileLink(LinkWhy::OtherKind).reason(), page(LinkWhy::OtherKind), "a folder, not a file");
    assert_eq!(page(LinkWhy::Busy), "This file can't be read just now", "a busy reader isn't a folder rule");
    assert_eq!(Refused::PageFileLink(LinkWhy::Busy).reason(), page(LinkWhy::Busy));
    assert_eq!(link_why(R::Busy), LinkWhy::Busy);
    assert_eq!(LinkFrom::File.refused(), Refused::PageFileLink(LinkWhy::Moved));
    for r in [Refused::MarkdownLink(LinkWhy::Other), Refused::PageMarkdownLink(LinkWhy::Other), Refused::PageTableLink(LinkWhy::Moved)] {
        assert!(!r.reason().contains("page's folder"), "{r:?}");
    }
    assert_eq!(
        [R::NotFound, R::Unreadable, R::NotMarkdown, R::Moved, R::Outside, R::Scheme, R::Busy].map(link_why),
        [LinkWhy::Missing, LinkWhy::Missing, LinkWhy::OtherKind, LinkWhy::Moved, LinkWhy::OutsideFolder, LinkWhy::Other, LinkWhy::Busy]
    );
}
```

Answers and acknowledgements act only on a notice still open, and only
as its kind allows: an answer-needed notice takes only its own actions
and no ✓, an acknowledge-only one only its ✓. Acknowledge All removes
every acknowledge-only notice and keeps the ones that need an answer. An
id is never reused, so a stale message names nothing new. This fails if
a stale or wrong message acts, or Acknowledge All takes a notice that
needs an answer.

```rust
#[test]
fn acknowledge_all_keeps_the_notices_that_need_an_answer() {
    let mut n = Notices::default();
    assert_eq!(n.act(1, NoticeAction::TrustNow), None, "no notice at all");
    assert!(!n.acknowledge(1));
    let tal = n.add(NoticeKind::TrustAtLaunch, "09:00".into()).unwrap();
    let a = n.add(NoticeKind::Refused(Refused::NotAnAddress), "09:01".into()).unwrap();
    let b = n.add(NoticeKind::ShellEnded("x".into()), "09:02".into()).unwrap();
    let c = n.add(NoticeKind::Refused(Refused::Folder), "09:03".into()).unwrap();
    assert_eq!((n.count(), n.acknowledgeable()), (4, 3));
    assert!(!n.acknowledge(tal), "a notice that needs an answer has no ✓");
    assert_eq!(n.act(a, NoticeAction::TrustNow), None, "an acknowledge-only notice has no action");
    assert_eq!(n.act(c + 1, NoticeAction::Settings), None, "never given");
    assert!(n.acknowledge(b));
    assert!(!n.acknowledge(b), "already gone");
    assert_eq!(n.acknowledge_all(), 2, "a and c");
    assert_eq!((n.count(), n.acknowledgeable()), (1, 0));
    assert_eq!(n.acknowledge_all(), 0, "none left to acknowledge");
    assert_eq!(n.sorted()[0].id, tal, "the one that needs an answer stays");
    assert_eq!(n.act(tal, NoticeAction::Settings), Some(NoticeAction::Settings));
    assert_eq!(n.act(tal, NoticeAction::Settings), None, "answered: gone");
    let d = n.add(NoticeKind::TrustAtLaunch, "09:04".into()).unwrap();
    assert!(d > c, "a new notice has a new id");
    assert_eq!(n.act(tal, NoticeAction::TrustNow), None, "an old id names nothing new");
    assert_eq!(n.count(), 1);
}
```

The order (the Human, 2026-12-04): newest first by default, oldest
first when chosen, by the order the notices came (their ids), whatever
their times say; the pane is sent them in that order, with the order
itself. This fails if the default is oldest first, the switch doesn't
reverse the list, or a change of order is misreported.

```rust
#[test]
fn notices_sort_newest_first_or_oldest_first() {
    let mut n = Notices::default();
    let a = n.add(NoticeKind::Refused(Refused::NotAnAddress), "12:00".into()).unwrap();
    let b = n.add(NoticeKind::TrustAtLaunch, "11:00".into()).unwrap();
    let c = n.add(NoticeKind::ShellEnded("x".into()), "12:00".into()).unwrap();
    let ids = |n: &Notices| n.state().items.iter().map(|i| i.id).collect::<Vec<_>>();
    assert!(n.newest_first(), "the default");
    assert_eq!(ids(&n), vec![c, b, a]);
    assert!(n.set_newest_first(false), "a change");
    assert!(!n.set_newest_first(false), "the same again: none");
    assert_eq!((ids(&n), n.state().newest), (vec![a, b, c], false));
    assert!(n.set_newest_first(true));
    assert_eq!(ids(&n), vec![c, b, a]);
    assert_eq!(n.latest().map(|x| x.id), Some(c), "the newest whatever the order");
}
```

What the pane and the bar are sent: each notice's id, title, details,
time, whether it takes a ✓, and its buttons (none for an
acknowledge-only one); the bell its count, whether the pane is open, and
the newest notice's words for the live region. The pane's state is sent
only when it changed, or when its page asks again (`forget_notices`);
the right pane is closed at the start and opens by `open_right`. This fails if the pages are sent anything else, a
state is sent twice, or the bell's count is wrong.

```rust
#[test]
fn the_notice_pane_and_the_bell_are_sent_the_notices() {
    let mut ui = Ui::new(Navigator::new(), String::new());
    assert!(!ui.right_open(), "closed at the start");
    let bell = ui.bar(BarPage::default(), false, false).expect("the first state").bell;
    assert_eq!((bell.count, bell.open, bell.latest, bell.progress), (0, false, None, None));
    let id = ui.notices.add(NoticeKind::TrustAtLaunch, "08:30".into()).unwrap();
    let ack = ui.notices.add(NoticeKind::Refused(Refused::NotAnAddress), "08:31".into()).unwrap();
    assert!(ui.open_right(RightTab::Notices) && !ui.open_right(RightTab::Notices));
    let json = serde_json::to_value(ui.notices_state().expect("the first state")).unwrap();
    assert_eq!(
        json,
        serde_json::json!({
            "items": [
                { "id": ack, "title": "This isn't an address", "detail": Refused::NotAnAddress.reason(), "when": "08:31",
                  "count": 1, "acknowledge": true, "buttons": [] },
                { "id": id, "title": "Started untrusted",
                  "detail": "Your trust-at-launch setting couldn't be read, so Mako started untrusted.", "when": "08:30",
                  "count": 1, "acknowledge": false,
                  "buttons": [{ "action": "trust-now", "label": "Trust now" }, { "action": "settings", "label": "Settings" }] },
            ],
            "newest": true,
            "acknowledgeable": 1,
        })
    );
    assert_eq!(ui.notices_state(), None, "unchanged: not sent again");
    ui.forget_notices();
    assert!(ui.notices_state().is_some(), "a page loaded again asks again");
    let bell = serde_json::to_value(ui.bar(BarPage::default(), false, false).expect("changed").bell).unwrap();
    assert_eq!(
        bell,
        serde_json::json!({ "count": 2, "open": true,
                            "latest": { "id": ack, "text": format!("This isn't an address. {}", Refused::NotAnAddress.reason()) },
                            "progress": null })
    );
    assert_eq!(ui.notices.acknowledge_all(), 1);
    assert_eq!(ui.bar(BarPage::default(), false, false).expect("changed").bell.count, 1);
    assert!(ui.notices_state().is_some(), "changed: sent");
}
```

At launch can't be read (the Human, 2026-12-01): a bad value, or a file
that can't be read at all, is `launch_unread`, and is not in the
Sidebar's notice; a file with only that problem gives no Sidebar notice,
and is still set aside at the first change. No file (a first launch), a
version-1 file without the key and a good value are all read. In a
version-2 file the key missing is damage, as a bad value is (the Human,
2026-12-04, Q1). This fails if a bad or missing value were taken for
as-quit unreported, or the Sidebar were given the trust-at-launch
problem.

```rust
fn current_without(key: &str) -> String {
    Settings::default().to_toml().lines().filter(|l| !l.starts_with(&format!("{key} ="))).map(|l| format!("{l}\n")).collect()
}

#[test]
fn an_unread_trust_at_launch_is_told_apart() {
    let current = Settings::default().to_toml();
    for text in ["version = 1\n", "version = 1\ntrust-at-launch = \"as-quit\"\n", "version = 1\ntrust-at-launch = \"always-untrusted\"\n", &current] {
        let r = Settings::read(text, false);
        assert!(!r.launch_unread && r.launch.is_none() && r.problems.is_empty(), "{text}: {r:?}");
    }
    let r = Settings::read("version = 1\nzoom = 7\ntrust-at-launch = \"always\"\n", false);
    assert!(r.launch_unread, "{r:?}");
    assert_eq!(r.problems.len(), 1, "the zoom's only: {r:?}");
    assert!(r.problems[0].starts_with("zoom ("), "{r:?}");
    assert!(r.launch.as_deref().is_some_and(|l| l.starts_with("trust-at-launch (")), "{r:?}");
    let r = Settings::read(&current_without("trust-at-launch"), false);
    assert!(r.launch_unread && r.problems.is_empty() && r.launch.as_deref() == Some("trust-at-launch (missing)"), "{r:?}");
    for whole in ["not toml [", "zoom = 1.5\n", "version = 9\n"] {
        let r = Settings::read(whole, false);
        assert!(r.launch_unread && r.launch.is_none() && r.problems.len() == 1, "{whole}: {r:?}");
    }

    let dir = settings_folder("launch-unread");
    let (file, _, notice) = SettingsFile::read(&dir, false);
    assert!(!file.launch_unread() && notice.is_none(), "no file: a first launch");
    std::fs::write(dir.join(SETTINGS_FILE), current.replace("\"as-quit\"", "3")).unwrap();
    let (mut file, s, notice) = SettingsFile::read(&dir, false);
    assert!(file.launch_unread(), "a bad value");
    assert_eq!(notice, None, "the notice pane's notice, not the Sidebar's");
    assert_eq!(s.trust_at_launch, TrustAtLaunch::AsQuit, "the setting itself at its default");
    let changed = Settings { zoom: 1.5, ..s };
    assert!(matches!(file.save(&changed), Saved::Written));
    let kept = std::fs::read_dir(&dir).unwrap().filter_map(|e| e.ok()).any(|e| {
        e.file_name().to_string_lossy().starts_with("settings.toml.damaged-")
    });
    assert!(kept, "the file with the bad value is set aside at the first change");
    std::fs::write(dir.join(SETTINGS_FILE), current.replace("\"as-quit\"", "\"x\"").replace("zoom = 1.0", "zoom = 7")).unwrap();
    let (file, _, notice) = SettingsFile::read(&dir, false);
    let notice = notice.expect("the zoom's notice");
    assert!(file.launch_unread() && notice.contains("zoom") && !notice.contains("trust-at-launch"), "{notice}");
    std::fs::write(dir.join(SETTINGS_FILE), "not toml [").unwrap();
    let (file, _, notice) = SettingsFile::read(&dir, false);
    assert!(file.launch_unread() && notice.is_some(), "a file not read at all: both");
    let _ = std::fs::remove_dir_all(&dir);
}
```

The version (the Human, 2026-12-04, Q1, D230): an older file,
version 1 to 4, is read with each key it lacks at its default (At
launch as it was at quit, a member following the switch, the account's
shell, the system's monospace font at 13 points, the Develop menu off,
unreported) and is written again at once as version 5, the settings it
held kept. A version-2 file as the browser before passwords in
addresses wrote it, a version-3 file as the browser before the
terminal's settings wrote it, and a version-4 file as the browser
before Show Develop menu wrote it, are no damage. A version-5 file lacking a key is
damaged: that key, a `[trust]` member, or the table, each reported as
missing and at its default, the file left as it is until the first
change. This fails if an old file were left old, lost a setting it
held, or were reported damaged for a key from after it, or a current
file's missing key passed unreported.

```rust
#[test]
fn an_older_settings_file_is_filled_and_rewritten_and_a_missing_key_is_damage() {
    assert_eq!(SETTINGS_VERSION, 5);
    let dir = settings_folder("older");
    std::fs::write(dir.join(SETTINGS_FILE), "version = 1\nzoom = 1.5\n[trust]\nhistory = \"always-safer\"\n").unwrap();
    let (file, s, notice) = SettingsFile::read(&dir, false);
    assert!(!file.launch_unread() && notice.is_none(), "an old file is no damage");
    assert_eq!((s.zoom, s.trust.history, s.trust_at_launch), (1.5, Link::Safer, TrustAtLaunch::AsQuit));
    let written = std::fs::read_to_string(dir.join(SETTINGS_FILE)).unwrap();
    assert_eq!(written, s.to_toml(), "written again at once, whole");
    assert!(written.starts_with("version = 5\n") && written.contains("trust-at-launch = \"as-quit\""), "{written}");
    let (_, again, notice) = SettingsFile::read(&dir, false);
    assert!(notice.is_none() && again == s, "the next launch reads a current file");
    assert_eq!(s.trust.address_passwords, Link::Follows, "a member the old file never had follows the switch");
    assert!(written.contains("address-passwords = \"follow-trust\"\n"), "and is written in: {written}");

    let v2 = Settings { zoom: 1.5, trust: TrustLinks::default().with(Member::History, Link::Safer), ..Settings::default() }
        .to_toml()
        .replace("version = 5\n", "version = 2\n")
        .replace("address-passwords = \"follow-trust\"\n", "")
        .replace("shell = \"\"\n", "")
        .replace("terminal-font = \"\"\n", "")
        .replace("terminal-font-size = 13\n", "")
        .replace("develop = false\n", "");
    let dir3 = settings_folder("older-v2");
    std::fs::write(dir3.join(SETTINGS_FILE), &v2).unwrap();
    let (file, s2, notice) = SettingsFile::read(&dir3, false);
    assert!(!file.launch_unread() && notice.is_none(), "a version-2 file without the new member is no damage: {notice:?}");
    assert_eq!((s2.zoom, s2.trust.history, s2.trust.address_passwords), (1.5, Link::Safer, Link::Follows));
    let written = std::fs::read_to_string(dir3.join(SETTINGS_FILE)).unwrap();
    assert_eq!(written, s2.to_toml(), "written again at once as version 5, whole");
    let _ = std::fs::remove_dir_all(&dir3);

    // Version 3, before the terminal's settings (D230's way): each
    // is its default, unreported, and the file is written again as 5.
    let v3 = Settings { zoom: 1.5, option_as_meta: true, ..Settings::default() }
        .to_toml()
        .replace("version = 5\n", "version = 3\n")
        .replace("shell = \"\"\n", "")
        .replace("terminal-font = \"\"\n", "")
        .replace("terminal-font-size = 13\n", "")
        .replace("develop = false\n", "");
    assert!(!v3.contains("terminal") && !v3.contains("shell"), "control: as version 3 wrote it: {v3}");
    let dir4 = settings_folder("older-v3");
    std::fs::write(dir4.join(SETTINGS_FILE), &v3).unwrap();
    let (file, s3, notice) = SettingsFile::read(&dir4, false);
    assert!(!file.launch_unread() && notice.is_none(), "a version-3 file without the terminal's settings is no damage: {notice:?}");
    assert_eq!((s3.zoom, s3.option_as_meta), (1.5, true), "what it held is kept");
    assert_eq!((s3.shell.as_str(), s3.terminal_font.as_str(), s3.terminal_font_size), ("", "", DEFAULT_TERMINAL_FONT_SIZE));
    let written = std::fs::read_to_string(dir4.join(SETTINGS_FILE)).unwrap();
    assert_eq!(written, s3.to_toml(), "written again at once as version 5, whole");
    assert!(written.contains("\nshell = \"\"\nterminal-font = \"\"\nterminal-font-size = 13\ndevelop = false\n"), "{written}");
    let (_, again, notice) = SettingsFile::read(&dir4, false);
    assert!(notice.is_none() && again == s3, "the next launch reads a current file");
    let _ = std::fs::remove_dir_all(&dir4);

    // Version 4, before Show Develop menu (D289): off, unreported, and the
    // file is written again as 5, what it held kept; no special case for
    // anyone who had used the terminal (D289: there is no one yet).
    let v4 = Settings { shell: "/bin/zsh".into(), terminal_font_size: 18, ..Settings::default() }
        .to_toml()
        .replace("version = 5\n", "version = 4\n")
        .replace("develop = false\n", "");
    assert!(!v4.contains("develop") && v4.contains("terminal-font-size = 18\n"), "control: as version 4 wrote it: {v4}");
    let r = Settings::read(&v4, false);
    assert!(r.older && r.problems.is_empty() && r.missing.is_empty() && !r.launch_unread, "a version-4 file is no damage: {r:?}");
    assert!(!r.settings.develop, "the Develop menu off");
    let dir5 = settings_folder("older-v4");
    std::fs::write(dir5.join(SETTINGS_FILE), &v4).unwrap();
    let (file, s4, notice) = SettingsFile::read(&dir5, false);
    assert!(!file.launch_unread() && notice.is_none(), "{notice:?}");
    assert_eq!((s4.develop, s4.shell.as_str(), s4.terminal_font_size), (false, "/bin/zsh", 18), "what it held is kept");
    let written = std::fs::read_to_string(dir5.join(SETTINGS_FILE)).unwrap();
    assert_eq!(written, s4.to_toml(), "written again at once as version 5, whole");
    assert!(written.starts_with("version = 5\n") && written.contains("\ndevelop = false\n"), "{written}");
    let (_, again, notice) = SettingsFile::read(&dir5, false);
    assert!(notice.is_none() && again == s4, "the next launch reads a current file");
    let _ = std::fs::remove_dir_all(&dir5);
    let aside = |dir: &Path| std::fs::read_dir(dir).unwrap().filter_map(|e| e.ok()).filter(|e| e.file_name().to_string_lossy().contains("damaged")).count();
    assert_eq!(aside(&dir), 0, "nothing set aside: nothing was damaged");

    std::fs::write(dir.join(SETTINGS_FILE), "version = 1\nzoom = 7\n").unwrap();
    let (_, s, notice) = SettingsFile::read(&dir, false);
    let notice = notice.expect("the zoom's notice");
    assert!(notice.contains("zoom") && notice.contains("was kept beside"), "{notice}");
    assert_eq!(aside(&dir), 1, "a damaged old file is set aside before it is written again");
    let written = std::fs::read_to_string(dir.join(SETTINGS_FILE)).unwrap();
    assert_eq!(s.zoom, 1.0, "the bad zoom at its default in memory");
    assert!(written.starts_with("version = 5\n") && written.contains("zoom = 7\n"), "the bad value kept as written: {written}");
    let (_, _, notice) = SettingsFile::read(&dir, false);
    assert!(notice.is_some_and(|n| n.contains("zoom (")), "still damage at the next launch");

    // A bad At launch is kept too, so the next launch is untrusted, as in
    // a version-2 file; only missing keys are filled (the Human, 2026-12-04).
    let dir2 = settings_folder("older-launch");
    std::fs::write(dir2.join(SETTINGS_FILE), "version = 1\ntrust-at-launch = \"sometimes\"\nmystery = 3\n").unwrap();
    let (file, s, _) = SettingsFile::read(&dir2, false);
    assert!(file.launch_unread() && s.trust_at_launch == TrustAtLaunch::AsQuit, "untrusted this launch");
    let written = std::fs::read_to_string(dir2.join(SETTINGS_FILE)).unwrap();
    assert!(written.starts_with("version = 5\n") && written.contains("trust-at-launch = \"sometimes\"") && written.contains("mystery = 3"), "{written}");
    let (again, _, notice) = SettingsFile::read(&dir2, false);
    assert!(again.launch_unread(), "and the next launch untrusted too, not as-quit: {written}");
    assert!(notice.is_some_and(|n| n.contains("mystery")), "the unknown key still reported");
    for key in ["home", "downloads", "zoom", "appearance", "option-as-meta", "shell", "terminal-font", "terminal-font-size", "develop"] {
        assert!(written.contains(&format!("\n{key} = ")), "{key} filled in: {written}");
    }
    assert!(
        written.contains("[trust]\naddress-passwords = \"follow-trust\"\nblocking = \"follow-trust\"\nhistory = \"follow-trust\"\nsite-data = \"follow-trust\"\n"),
        "{written}"
    );
    let _ = std::fs::remove_dir_all(&dir2);

    for key in ["home", "downloads", "zoom", "appearance", "option-as-meta", "shell", "terminal-font", "terminal-font-size", "develop", "trust"] {
        let text = if key == "trust" {
            let full = Settings::default().to_toml();
            full[..full.find("[trust]").unwrap()].to_string()
        } else {
            current_without(key)
        };
        let r = Settings::read(&text, false);
        assert_eq!(r.problems, vec![format!("{key} (missing)")], "{key}: {r:?}");
        assert!(!r.launch_unread && !r.older, "{key}");
    }
    let text = Settings::default().to_toml().replace("site-data = \"follow-trust\"\n", "");
    assert_eq!(Settings::read(&text, false).problems, vec!["trust.site-data (missing)".to_string()]);
    let text = Settings::default().to_toml().replace("address-passwords = \"follow-trust\"\n", "");
    assert_eq!(Settings::read(&text, false).problems, vec!["trust.address-passwords (missing)".to_string()]);
    std::fs::write(dir.join(SETTINGS_FILE), current_without("zoom")).unwrap();
    let (_, _, notice) = SettingsFile::read(&dir, false);
    assert!(notice.is_some_and(|n| n.contains("zoom (missing)") && n.contains("left as it is")), "a current file is not rewritten at launch");
    assert_eq!(std::fs::read_to_string(dir.join(SETTINGS_FILE)).unwrap(), current_without("zoom"));
    let _ = std::fs::remove_dir_all(&dir);
}
```

An older file lacking a setting its version required (the Human's
ruling, by D230's rule): a version-3 file without `trust-at-launch` asks
(`Missing::TrustAtLaunch`), is no damage, and holds Always untrusted
meanwhile, so it launches untrusted though trusted at quit; without
members, each is asked and at its safer form. Each version's own set
counts: version 2 never held passwords in addresses, version 1 required
nothing, a version-3 file with no `[trust]` asks every member, and
another required key missing is damage. The file is left as it is
while asked, so the next launch asks again; another change saved first
writes version 5 with the question still open (`ask`), still asked at
the next launch; the answer takes it out, and then nothing is asked. A
whole version-3 file asks nothing. This fails if a required trust
setting missing is taken at its looser default, a key a version never
had is asked, or an unanswered question is lost by a rewrite at launch
or by another change.

```rust
fn v3_settings() -> String {
    Settings::default()
        .to_toml()
        .replace("version = 5\n", "version = 3\n")
        .replace("shell = \"\"\n", "")
        .replace("terminal-font = \"\"\n", "")
        .replace("terminal-font-size = 13\n", "")
        .replace("develop = false\n", "")
}

#[test]
fn an_older_file_missing_a_trust_setting_it_required_asks_and_starts_safe() {
    let v3 = v3_settings();
    let r = Settings::read(&v3, false);
    assert!(r.older && r.missing.is_empty() && r.problems.is_empty(), "control: a whole v3 file asks nothing: {r:?}");

    let no_launch = v3.replace("trust-at-launch = \"as-quit\"\n", "");
    let r = Settings::read(&no_launch, false);
    assert_eq!(r.missing, vec![Missing::TrustAtLaunch], "{r:?}");
    assert!(r.problems.is_empty() && !r.launch_unread, "a question, not damage: {r:?}");
    assert_eq!(r.settings.trust_at_launch, TrustAtLaunch::AlwaysUntrusted, "the safe way meanwhile");
    assert!(!r.settings.trust_at_launch.at_launch(true), "so it launches untrusted, though trusted at quit");

    let no_member = v3.replace("history = \"follow-trust\"\n", "").replace("address-passwords = \"follow-trust\"\n", "");
    let r = Settings::read(&no_member, false);
    assert_eq!(r.missing, vec![Missing::Member(Member::History), Missing::Member(Member::AddressPasswords)], "{r:?}");
    assert_eq!((r.settings.trust.history, r.settings.trust.address_passwords, r.settings.trust.blocking), (Link::Safer, Link::Safer, Link::Follows));

    // Each version's own required set (D230): version 2 had no
    // address-passwords, and version 1 required nothing.
    let v2 = no_member.replace("version = 3\n", "version = 2\n");
    assert_eq!(Settings::read(&v2, false).missing, vec![Missing::Member(Member::History)], "v2 never held address-passwords");
    let v1 = no_launch.replace("version = 3\n", "version = 1\n").replace("history = \"follow-trust\"\n", "");
    let r = Settings::read(&v1, false);
    assert!(r.missing.is_empty() && r.problems.is_empty() && r.settings.trust_at_launch == TrustAtLaunch::AsQuit, "{r:?}");
    let no_table = format!("{}\n", v3[..v3.find("[trust]").unwrap()].trim_end());
    assert_eq!(Settings::read(&no_table, false).missing, MEMBERS.map(Missing::Member).to_vec(), "no [trust] at all: every member asked");
    let no_zoom = v3.replace("zoom = 1.0\n", "");
    let r = Settings::read(&no_zoom, false);
    assert_eq!((r.problems.clone(), r.missing.clone()), (vec!["zoom (missing)".to_string()], vec![]), "another required key missing is damage: {r:?}");
    // Version 4 required what version 3 did and the terminal's three, but
    // never Show Develop menu (D289).
    let v4 = Settings::default().to_toml().replace("version = 5\n", "version = 4\n").replace("develop = false\n", "");
    let r = Settings::read(&v4.replace("trust-at-launch = \"as-quit\"\n", ""), false);
    assert_eq!((r.missing.clone(), r.problems.clone()), (vec![Missing::TrustAtLaunch], vec![]), "v4 required At launch: {r:?}");
    let r = Settings::read(&v4.replace("terminal-font-size = 13\n", ""), false);
    assert_eq!((r.problems.clone(), r.missing.clone()), (vec!["terminal-font-size (missing)".to_string()], vec![]), "and the terminal's: {r:?}");
    let r = Settings::read(&v4, false);
    assert!(r.older && r.problems.is_empty() && r.missing.is_empty() && !r.settings.develop, "but not develop: {r:?}");

    // The file: left as it is while asked, so the next launch asks again.
    // Another change saved before an answer keeps the question open in
    // version 5 (`ask`), so a launch after it asks again; only the answer
    // takes it out.
    let dir = settings_folder("older-asks");
    std::fs::write(dir.join(SETTINGS_FILE), &no_launch).unwrap();
    let (mut file, s, notice) = SettingsFile::read(&dir, false);
    assert_eq!((s.ask.clone(), notice), (vec![Missing::TrustAtLaunch], None));
    assert_eq!(std::fs::read_to_string(dir.join(SETTINGS_FILE)).unwrap(), no_launch, "not rewritten while asked");
    let (_, again, _) = SettingsFile::read(&dir, false);
    assert_eq!(again.ask, vec![Missing::TrustAtLaunch], "asked again at the next launch");
    assert!(matches!(file.save(&Settings { zoom: 1.5, ..s.clone() }), Saved::Written), "another setting changed first");
    let written = std::fs::read_to_string(dir.join(SETTINGS_FILE)).unwrap();
    assert!(written.starts_with("version = 5\n") && written.contains("ask = [\"trust-at-launch\"]\n"), "{written}");
    let (_, after, notice) = SettingsFile::read(&dir, false);
    assert_eq!((after.ask.clone(), after.trust_at_launch, after.zoom, notice), (vec![Missing::TrustAtLaunch], TrustAtLaunch::AlwaysUntrusted, 1.5, None), "still asked, safe meanwhile");
    assert!(matches!(file.save(&Settings { zoom: 1.5, ask: vec![], ..s }), Saved::Written), "the safe answer");
    let written = std::fs::read_to_string(dir.join(SETTINGS_FILE)).unwrap();
    assert!(!written.contains("ask") && written.contains("trust-at-launch = \"always-untrusted\"\n"), "{written}");
    let (_, after, notice) = SettingsFile::read(&dir, false);
    assert!(after.ask.is_empty() && notice.is_none(), "answered: asked no more");
    std::fs::write(dir.join(SETTINGS_FILE), &no_launch).unwrap();
    let (mut file, s, _) = SettingsFile::read(&dir, false);
    assert!(matches!(file.save(&Settings { trust_at_launch: TrustAtLaunch::AsQuit, ask: vec![], ..s }), Saved::Written));
    let (_, s, _) = SettingsFile::read(&dir, false);
    assert!(s.ask.is_empty() && s.trust_at_launch == TrustAtLaunch::AsQuit, "the other answer kept");
    let _ = std::fs::remove_dir_all(&dir);
}

```

A question still open is kept in version 4 (`ask`, each by its key),
written only while one is open, and read again: each is asked, its
setting at its safe value whatever the file says. One of two answered
leaves the other, and a question listed twice is written once. An `ask`
that can't say which were open (not a list, empty, or none of its
entries valid) is damage, reported, and asks every trust setting, so
the launch is untrusted though the file says as-quit; a partly bad
list asks its valid entries and reports the rest. The notice's words
are true at every launch. This fails if a question open at a save is
lost, one answered comes back, or a damaged `ask` lets the file's
looser value through. The Sidebar's notice for a damaged `ask` says
the trust settings still to choose are at their safer values, and
without a question says only defaults; the question's own words say
nothing of why it was asked, so they hold for a damaged `ask` too.

```rust
#[test]
fn a_question_still_open_is_kept_in_the_file_and_asked_again() {
    let asked = Settings { ask: vec![Missing::TrustAtLaunch, Missing::Member(Member::History)], ..Settings::default() };
    let text = asked.to_toml();
    assert!(text.contains("ask = [\"trust-at-launch\", \"trust.history\"]\n"), "{text}");
    assert!(!Settings::default().to_toml().contains("ask"), "written only while a question is open");
    let r = Settings::read(&text, false);
    assert!(r.problems.is_empty() && !r.older, "{r:?}");
    assert_eq!(r.missing, asked.ask, "each asked again");
    assert_eq!((r.settings.trust_at_launch, r.settings.trust.history), (TrustAtLaunch::AlwaysUntrusted, Link::Safer), "the safe values in effect, whatever the file says");
    // One of two answered (set in Settings): the other is still asked.
    let one = Settings { ask: vec![Missing::Member(Member::History)], trust_at_launch: TrustAtLaunch::AsQuit, ..asked.clone() };
    let r = Settings::read(&one.to_toml(), false);
    assert_eq!((r.missing, r.settings.trust_at_launch, r.settings.trust.history), (vec![Missing::Member(Member::History)], TrustAtLaunch::AsQuit, Link::Safer));
    // A damaged ask can't say which questions were open: every trust
    // setting is asked, the safer way, with the damage reported.
    let every: Vec<Missing> = std::iter::once(Missing::TrustAtLaunch).chain(MEMBERS.map(Missing::Member)).collect();
    for (bad, why) in [
        ("ask = [\"zoom\"]", "isn't trust-at-launch"),
        ("ask = [7]", "isn't trust-at-launch"),
        ("ask = \"trust-at-launch\"", "not a list"),
        ("ask = []", "no setting to ask about"),
    ] {
        let text = Settings::default().to_toml().replace("\n[trust]", &format!("{bad}\n\n[trust]"));
        assert!(text.contains("trust-at-launch = \"as-quit\""), "control: the file says as-quit");
        let r = Settings::read(&text, false);
        assert!(r.problems.len() == 1 && r.problems[0].starts_with("ask (") && r.problems[0].contains(why), "{bad}: {r:?}");
        assert_eq!(r.missing, every, "{bad}: every trust setting asked");
        assert_eq!(r.settings.trust_at_launch, TrustAtLaunch::AlwaysUntrusted, "{bad}: so the launch is untrusted");
        assert!(MEMBERS.iter().all(|&m| r.settings.trust.get(m) == Link::Safer), "{bad}: every member at its safer form");
    }
    // Partly bad: its valid entries asked, the rest reported; repeats once.
    let text = Settings::default().to_toml().replace("\n[trust]", "ask = [\"trust.history\", \"zoom\", \"trust.history\"]\n\n[trust]");
    let r = Settings::read(&text, false);
    assert_eq!((r.missing.clone(), r.problems.len()), (vec![Missing::Member(Member::History)], 1), "{r:?}");
    assert_eq!(r.settings.trust_at_launch, TrustAtLaunch::AsQuit, "a valid list asks only what it names");
    // The Sidebar's notice says where the settings are: at their
    // defaults, and the trust settings still to choose at their safer values.
    let dir = settings_folder("damaged-ask");
    std::fs::write(dir.join(SETTINGS_FILE), Settings::default().to_toml().replace("\n[trust]", "ask = 3\n\n[trust]")).unwrap();
    let (_, _, notice) = SettingsFile::read(&dir, false);
    let notice = notice.expect("the damage is said");
    assert!(notice.contains("They are at their defaults; trust settings still to choose are at their safer values."), "{notice}");
    std::fs::write(dir.join(SETTINGS_FILE), Settings::default().to_toml().replace("zoom = 1.0", "zoom = 7")).unwrap();
    let (_, _, notice) = SettingsFile::read(&dir, false);
    assert!(notice.is_some_and(|n| n.contains("They are at their defaults. ")), "nothing asked: defaults alone");
    let _ = std::fs::remove_dir_all(&dir);
    let twice = Settings { ask: vec![Missing::TrustAtLaunch, Missing::TrustAtLaunch], ..Settings::default() };
    assert!(twice.to_toml().contains("ask = [\"trust-at-launch\"]\n"), "written once: {}", twice.to_toml());
    for m in [Missing::TrustAtLaunch, Missing::Member(Member::AddressPasswords)] {
        assert_eq!(Missing::from_key(&m.key()), Some(m));
    }
    assert_eq!(Missing::from_key("trust.nothing"), None);
}

```

Its notice asks with the setting's own choices, in the Settings window's
words: for At launch, Keep untrusted at launch or Use "as it was at
quit"; for a member, Keep its safer form or Follow the trust switch. It
is no acknowledge-only notice, one per question, and lasts while its
question stands. This fails if the buttons aren't the setting's own
words, or the notice outlives its answer.

```rust
#[test]
fn a_missing_settings_notice_offers_the_settings_own_choices() {
    let launch = NoticeKind::SettingMissing(Missing::TrustAtLaunch);
    assert_eq!(launch.actions(), &[NoticeAction::KeepSafe, NoticeAction::UseDefault]);
    assert_eq!(launch.label(NoticeAction::KeepSafe), "Keep untrusted at launch");
    assert_eq!(launch.label(NoticeAction::UseDefault), "Use \u{201c}as it was at quit\u{201d}");
    assert_eq!(
        launch.detail(),
        "Mako needs your choice for At launch. Until you choose, Mako starts untrusted.",
        "true at every launch, the file holding the safe value or not"
    );
    let member = NoticeKind::SettingMissing(Missing::Member(Member::History));
    assert_eq!(member.label(NoticeAction::KeepSafe), "Keep \u{201c}Never record\u{201d}", "the Settings window's own words");
    assert_eq!(member.label(NoticeAction::UseDefault), "Follow the trust switch");
    assert_eq!(
        member.detail(),
        "Mako needs your choice for History in Trust. Until you choose, it is \u{201c}Never record\u{201d}."
    );
    let page = include_str!("../assets/chrome/settings.html");
    for m in MEMBERS {
        assert!(page.contains(&format!(">{}</option>", m.safer_label())), "{m:?}'s safer label is the page's");
    }
    assert!(!launch.acknowledge_only() && launch.has_condition() && launch.settings_tab() == SettingsTab::Trust);
    let asked = NoticeConditions { missing: vec![Missing::TrustAtLaunch], ..NoticeConditions::default() };
    assert!(launch.relevant(&asked) && !member.relevant(&asked), "each while its own question stands");
    let mut n = Notices::default();
    let id = n.add(launch.clone(), "10:00".into()).unwrap();
    assert_eq!(n.add(launch, "10:01".into()), None, "one per question");
    assert_eq!(n.prune(&NoticeConditions::default()), vec![id], "gone once answered, in the notice or in Settings");
}
```

A settings write that fails never leaves no file (review of W2,
2026-12-04): the new text goes to a temporary file first, and a damaged
file is set aside only once that is written, so a write that fails
leaves `settings.toml` as it was, and nothing beside it. A version-1
file whose update fails is said in the Sidebar's notice, with or without
other damage, and a later failed save is said too. A temporary file's
place taken by a folder makes every write here fail. This fails if a
failed write lost the file, a failed update went unsaid, or it silenced
the next failure.

```rust
#[test]
fn a_failed_settings_write_keeps_the_file_and_is_said() {
    let dir = settings_folder("write-fails");
    let blocker = dir.join(format!("{SETTINGS_FILE}.tmp-{}", std::process::id()));
    let names = |dir: &Path| {
        let mut n: Vec<String> = std::fs::read_dir(dir).unwrap().filter_map(|e| e.ok()).map(|e| e.file_name().to_string_lossy().into_owned()).collect();
        n.sort();
        n
    };
    let damaged = current_without("zoom");
    std::fs::write(dir.join(SETTINGS_FILE), &damaged).unwrap();
    let (mut file, s, notice) = SettingsFile::read(&dir, false);
    assert!(notice.is_some_and(|n| n.contains("zoom (missing)")));
    std::fs::create_dir(&blocker).unwrap();
    let Saved::Failed { notice, .. } = file.save(&Settings { zoom: 1.5, ..s.clone() }) else { panic!("the write can't be made") };
    assert!(notice.is_some_and(|n| n.starts_with("The settings couldn't be saved")));
    assert_eq!(std::fs::read_to_string(dir.join(SETTINGS_FILE)).unwrap(), damaged, "the damaged file is still there, whole");
    assert_eq!(names(&dir), vec![SETTINGS_FILE.to_string(), format!("{SETTINGS_FILE}.tmp-{}", std::process::id())], "nothing set aside");
    std::fs::remove_dir(&blocker).unwrap();
    assert!(matches!(file.save(&Settings { zoom: 1.5, ..s }), Saved::Written), "the next save tries again");
    assert_eq!(names(&dir).len(), 2, "the file and the damaged one kept beside it: {:?}", names(&dir));
    assert!(names(&dir)[1].starts_with("settings.toml.damaged-"));

    for (old, other_damage) in [("version = 1\nzoom = 1.5\n", false), ("version = 1\nzoom = 7\n", true)] {
        let dir = settings_folder(if other_damage { "update-fails-damaged" } else { "update-fails" });
        let blocker = dir.join(format!("{SETTINGS_FILE}.tmp-{}", std::process::id()));
        std::fs::write(dir.join(SETTINGS_FILE), old).unwrap();
        std::fs::create_dir(&blocker).unwrap();
        let (mut file, s, notice) = SettingsFile::read(&dir, false);
        let notice = notice.expect("the failed update is said");
        assert!(notice.contains("couldn't be updated to this version"), "{notice}");
        assert_eq!(notice.contains("zoom ("), other_damage, "{notice}");
        assert_eq!(std::fs::read_to_string(dir.join(SETTINGS_FILE)).unwrap(), old, "left as it was");
        assert_eq!(names(&dir).len(), 2, "nothing set aside: {:?}", names(&dir));
        let Saved::Failed { notice, .. } = file.save(&Settings { zoom: 1.25, ..s }) else { panic!("still blocked") };
        assert!(notice.is_some(), "a later failed save is said too");
        std::fs::remove_dir(&blocker).unwrap();
        let _ = std::fs::remove_dir_all(&dir);
    }
    let _ = std::fs::remove_dir_all(&dir);
}
```

### The pane's state

The pane is sent every row, with the selected one marked, each page with
its detail line and whether it runs, and the notice. A web page with no
address yet, added to the sample as `r5`, has the detail "Empty"; a local
file, `r6`, has "Local file", running or not, not "Empty", although it
has no host either (D90); and a launcher, `r7`, is titled "New", whatever title its page
holds, with the detail "Launcher", the kind of thing it is (Q17). All
three are loose rows put between the sample's loose rows and its section.
A row in a section is sent with the section's id, a loose row with none;
the sections are sent in the list's order, each with its name, whether it
is collapsed and the index of the row where it starts, an empty one's
the row after it. A web page that is not running (D218) has its host as
its detail line, as a running one does, and its full address as its
`tooltip`; a running page, a page with no address and a launcher have
none (the Human, 2026-12-04). This fails if a row is marked wrongly, a
detail line, a tooltip or a section is wrong, or the state is not the
rows and sections in the list's order.

```rust
#[test]
fn the_pane_is_sent_the_rows_and_the_notice() {
    let mut rows = sample_items();
    rows.insert(2, loose(row("r5", Page { url: String::new(), ..page("p3", Kind::Page) }, None)));
    rows.insert(3, loose(row("r6", Page { url: "file:///home/u/notes/index.html".into(), ..page("p4", Kind::Page) }, None)));
    rows.insert(4, loose(row("r7", page("p5", Kind::Launcher), None)));
    rows.push(section("s9", "Empty", Vec::new()));
    let mut ui = Ui::new(Navigator::from_items(rows), "a notice".to_string());
    ui.rows.select("r2");
    let s = ui.pane(|id| id == "e2");
    assert_eq!(s.notice, "a notice");
    let rows: Vec<(&str, bool)> = s.rows.iter().map(|r| (r.id.as_str(), r.selected)).collect();
    assert_eq!(rows, [("r1", false), ("r4", false), ("r5", false), ("r6", false), ("r7", false), ("r2", true), ("r3", false)]);
    let pane_page = |id: &str, detail: &str, tooltip: &str, kind: Kind, running, active| PanePage {
        id: id.into(),
        title: id.into(),
        detail: detail.into(),
        kind,
        running,
        active,
        can_add_favorite: kind == Kind::Page && detail != "Empty",
        tooltip: tooltip.into(),
    };
    assert_eq!(s.rows[0].pages, [pane_page("p1", "Terminal", "", Kind::Terminal, false, false)]);
    assert_eq!(
        s.rows[5].pages,
        [
            pane_page("e1", "e1.example", "https://e1.example/", Kind::Page, false, true),
            pane_page("e2", "e2.example", "", Kind::Page, true, false),
        ]
    );
    assert_eq!((s.rows[5].section.as_str(), s.rows[6].section.as_str(), s.rows[0].section.as_str()), ("s1", "s1", ""));
    let section = |id: &str, name: &str, collapsed, at| PaneSection { id: id.into(), name: name.into(), collapsed, at };
    assert_eq!(s.sections, [section("s1", "Local", false, 5), section("s9", "Empty", false, 7)]);
    // A collapsed section's rows are still sent, with its state; an empty
    // section first in the list starts at 0, as the row after it does.
    assert!(ui.rows.set_collapsed("s1", true));
    ui.rows.new_section(0, "First");
    let s = ui.pane(|_| false);
    assert_eq!(s.rows.len(), 7);
    assert_eq!((s.sections[0].name.as_str(), s.sections[0].at), ("First", 0));
    assert_eq!(s.sections[1], section("s1", "Local", true, 5));
    assert_eq!(s.rows[2].pages, [pane_page("p3", "Empty", "", Kind::Page, false, false)]);
    assert_eq!(s.rows[3].pages, [pane_page("p4", "Local file", "file:///home/u/notes/index.html", Kind::Page, false, false)]);
    let running = &ui.pane(|_| true).rows[3].pages[0];
    assert_eq!((running.detail.as_str(), running.tooltip.as_str()), ("Local file", ""), "a running local file");
    assert_eq!(
        s.rows[4].pages,
        [PanePage {
            id: "p5".into(),
            title: "New".into(),
            detail: "Launcher".into(),
            kind: Kind::Launcher,
            running: false,
            active: false,
            can_add_favorite: false,
            tooltip: String::new(),
        }]
    );
}
```

The pane draws a collapsed section's rows only while one is selected
(the Human's ruling of 2026-11-24): that row, under the header, the
section still collapsed. What it draws from is each row's `selected` and
the section's `collapsed`, so a collapsed section's selected row is sent
selected, and once another row is selected (Next row, which leaves the
section at once) it is sent as the others are, and is tucked back. This fails if a collapsed section's rows lose the
selection, or the section opens because its row is selected.

```rust
#[test]
fn a_collapsed_sections_selected_row_is_sent_selected() {
    let mut ui = Ui::new(Navigator::from_items(sample_items()), String::new());
    assert!(ui.rows.select("r2") && ui.rows.set_collapsed("s1", true));
    let shown = |ui: &Ui| {
        let s = ui.pane(|_| false);
        let selected: Vec<(String, String)> = s.rows.iter().filter(|r| r.selected).map(|r| (r.id.clone(), r.section.clone())).collect();
        (selected, s.sections.iter().map(|x| x.collapsed).collect::<Vec<_>>())
    };
    assert_eq!(shown(&ui), (vec![("r2".to_string(), "s1".to_string())], vec![true]), "selected in its collapsed section");
    assert!(ui.rows.select_next(true));
    assert_eq!(shown(&ui), (vec![("r1".to_string(), String::new())], vec![true]), "Next row: the next row drawn, none of the section's");
}
```

A row of three is sent with its three pages, in order (D177): the pane
draws each row from its `pages`, one pill per page. This fails if a row's
third page is left out, or the pages are sent in another order.

```rust
#[test]
fn the_pane_is_sent_every_page_of_a_row_in_order() {
    let mut ui = Ui::new(three(), String::new());
    ui.rows.select("t1");
    let s = ui.pane(|_| false);
    let rows: Vec<(&str, Vec<&str>)> = s.rows.iter().map(|r| (r.id.as_str(), r.pages.iter().map(|p| p.id.as_str()).collect())).collect();
    assert_eq!(rows, [("t1", vec!["a1", "a2", "a3"]), ("t2", vec!["b1"]), ("t3", vec!["c1", "c2"]), ("t4", vec!["d1"])]);
    assert!(s.rows[0].selected);
}
```

The pane marks the active viewer (D176): the selected row, and in it the
active page, the focused one, alone among every page of every row. It
follows a click on a view, a pill's click and a row selected; with nothing
selected no page is marked. This fails if a page of another row is marked,
two are, or the mark stays on the first page after the focus moved.

```rust
#[test]
fn the_pane_marks_the_active_page_alone() {
    let active = |ui: &Ui| -> Vec<String> {
        let s = ui.pane(|_| false);
        s.rows.iter().flat_map(|r| &r.pages).filter(|p| p.active).map(|p| p.id.clone()).collect()
    };
    let mut ui = Ui::new(three(), String::new());
    assert!(active(&ui).is_empty(), "nothing selected");
    ui.rows.select("t1");
    assert_eq!(active(&ui), ["a1"]);
    ui.rows.click(2);
    assert_eq!(active(&ui), ["a3"], "a click on the third view");
    assert!(ui.rows.select_page("t1", "a2"));
    assert_eq!(active(&ui), ["a2"], "a click on the second pill");
    assert!(ui.rows.select_page("t3", "c2"));
    assert_eq!(active(&ui), ["c2"], "a pill of another row");
    assert!(ui.pane(|_| false).rows.iter().all(|r| r.selected == (r.id == "t3")), "its row is the one selected");
    ui.rows.select("t2");
    assert_eq!(active(&ui), ["b1"], "a single row's page");
}
```

### No page icons

No pill carries a page icon (D170, reopened: the Human chose none,
2026-12-19): the pane's state, and each list item's page, has no `icon`
field at all. This fails if one is sent again.

```rust
#[test]
fn no_pill_is_sent_a_page_icon() {
    let ui = Ui::new(three(), String::new());
    let state = serde_json::to_value(ui.pane(|_| true)).expect("the pane's state");
    let pages: Vec<&serde_json::Value> = state["rows"].as_array().expect("rows").iter().flat_map(|r| r["pages"].as_array().expect("pages")).collect();
    assert!(!pages.is_empty());
    assert!(pages.iter().all(|p| p.get("icon").is_none()), "{pages:?}");
    let item = serde_json::to_value(item_page("https://e1.example/", Some("E1"), "e1.example".into())).expect("an item's page");
    assert_eq!(item, serde_json::json!({ "title": "E1", "detail": "e1.example" }));
}
```

## The user's navigation

These tests play the engine's part: they mark the user's navigations,
commit pages and cancel loads, and check what the view's navigator reports.

A new view's navigator has no page; a commit makes its URL the page showing,
and the next commit replaces it. This fails if a commit stops recording its
URL.

```rust
#[test]
fn the_committed_page_is_the_last_commit() {
    let mut n = ViewNavigator::default();
    assert_eq!(n.committed(), None);
    n.commit("https://a.example/");
    n.commit("https://b.example/");
    assert_eq!(n.committed(), Some("https://b.example/"));
}
```

The navigation id an answer carries matches the view's only while
nothing has committed since it was taken: another page, the same
address again (a page left and come back to, or reloaded), and a
navigation that is only marked, refused or failed (nothing committed)
leaves it. This fails if a late answer for a page the view has left
could still be acted on, or a page's own answer is dropped for nothing.

```rust
#[test]
fn a_navigation_id_is_new_with_every_commit_and_only_then() {
    let mut n = ViewNavigator::default();
    n.commit("file:///notes/late.html");
    let asked = n.navigation();
    n.user_started(Some("file:///notes/other.html"));
    n.refused("file:///notes/b.md");
    n.failed("file:///notes/other.html");
    assert_eq!(n.navigation(), asked, "nothing committed: the page that asked is still showing");
    n.commit("file:///notes/other.html");
    assert_ne!(n.navigation(), asked, "another page");
    let other = n.navigation();
    n.commit("file:///notes/late.html");
    assert_ne!(n.navigation(), asked, "the same address again is a new page");
    assert_ne!(n.navigation(), other);
}
```

A dropped address refuses a navigation of the view only if it is to
exactly that address, compared in the parser's standard form, and only
once. A navigation to another address (an iframe's, say) is allowed and
leaves the mark. Without a drop nothing is refused. The user starting a
navigation, or pressing on the view, ends the mark (D144). This fails if
the mark refuses another address, is used up by one, outlives its
refusal, or survives the user's own navigation or press.

```rust
#[test]
fn a_dropped_address_refuses_only_the_next_navigation_to_it() {
    let mut n = ViewNavigator::default();
    assert!(!n.refuses_drop("https://a.example/"), "nothing dropped");
    n.dropped("https://A.example");
    assert!(n.refuses_drop("https://a.example/"), "the same address, written another way");
    assert!(!n.refuses_drop("https://a.example/"), "used up");
    n.dropped("https://a.example/");
    assert!(!n.refuses_drop("https://b.example/"), "another address");
    assert!(n.refuses_drop("https://a.example/"), "not used up by the other navigation");
    assert!(!n.refuses_drop("https://a.example/"), "used up by its refusal");
    n.dropped("file:///tmp/a.html");
    n.user_started(None);
    assert!(!n.refuses_drop("file:///tmp/a.html"), "ended by the user's navigation");
    n.dropped("file:///tmp/a.html");
    n.pressed();
    assert!(!n.refuses_drop("file:///tmp/a.html"), "ended by a press");
}
```

The first commit is the user's, since nothing had loaded; after it, a commit
is the user's only when the mark was set, and the mark is used up by it.
This fails if the mark outlives the commit (every later page commit would
save) or isn't reported (the user's commit wouldn't save, D58).

```rust
#[test]
fn a_commit_is_the_users_when_marked_or_first() {
    let mut n = ViewNavigator::default();
    assert!(n.commit("https://a.example/"), "the first commit");
    assert!(!n.commit("https://b.example/"), "a page's own commit");
    n.user_started(Some("https://c.example/"));
    assert!(n.commit("https://c.example/"), "the user's commit");
    n.user_started(None);
    n.user_started(Some("https://e.example/"));
    assert!(n.commit("https://redirected.example/"), "the user's commit, at another address");
    assert!(!n.commit("https://d.example/"), "the mark was used up");
}
```

The user's stop clears every mark, so the page's next commit isn't taken
as the user's. This fails if `cancel` leaves a mark.

```rust
#[test]
fn cancel_clears_the_mark() {
    let mut n = ViewNavigator::default();
    n.commit("https://a.example/");
    n.user_started(Some("https://b.example/"));
    n.user_started(None);
    n.cancel();
    assert!(!n.commit("https://b.example/"));
}
```

A failed load ends only its own mark: the one with its address, written in
any form the parser reads as the same, or else one with no address. The
superseded load's failure (the user typed `/slow`, then `/red`) leaves the
mark of `/red`, whose commit is then the user's. A failure at an address no
mark has, with only addressed marks, is a load the user didn't start, and
ends nothing. This fails if a failure ends another load's mark, or doesn't
end its own.

```rust
#[test]
fn a_failure_ends_only_its_own_loads_mark() {
    let mut n = ViewNavigator::default();
    n.commit("https://a.example/");
    n.user_started(Some("https://a.example/slow"));
    n.user_started(Some("https://a.example/red"));
    n.failed("https://A.example/slow");
    assert!(n.commit("https://a.example/red"), "the superseded load's failure left the newer mark");

    n.user_started(Some("https://a.example/red"));
    n.failed("https://a.example/elsewhere");
    assert!(n.commit("https://a.example/red"), "a failure at another address leaves the mark");

    n.user_started(Some("https://a.example/one"));
    n.failed("https://a.example/one");
    assert!(!n.commit("https://a.example/page"), "its own failure ends the mark");

    n.user_started(Some("https://a.example/two"));
    n.user_started(None);
    n.failed("https://a.example/back");
    assert!(n.commit("https://a.example/two"), "a failure with no mark of its address ends one with none");

    n.user_started(None);
    n.failed("https://a.example/back");
    assert!(!n.commit("https://a.example/page"), "back's failure ends back's mark");
}
```

A commit of `about:blank` is WebKit's swap of a page for a blank one
(a page on a port the engine won't load from, `http://localhost:9/`) only
when the browser asked the view to load a real address and nothing has
ended that load since; it names the address asked for, and over a blank
page too (Reload on the error page). The browser asking for nothing (a
new view's first blank page, a pop-up's), Back, Forward or Reload (no
address), the browser asking for `about:blank` itself, and a commit of
the address asked for, or of another (a redirect, a page's own
navigation that committed), are no swap. A load of ours is ended by a
commit, the user's stop (`cancel`), any failure whatever its address (a
redirected load's, reported at its new address; a page's own navigation
ending ours), the page's process ending, and another load of ours
superseding it. A same-document address (only a fragment of the page
showing, which WebKit only scrolls to) and an address that isn't a web
address (a saved `javascript:` one) are never recorded. This fails if a
real navigation to `about:blank` is taken for a swap, a stale load of
ours is, or a swap is missed.

```rust
#[test]
fn a_blank_commit_after_our_own_load_with_nothing_ending_it_is_a_swap() {
    let swap = |n: &ViewNavigator| n.swapped_for("about:blank");
    let mut n = ViewNavigator::default();
    assert_eq!(swap(&n), None, "nothing asked: a new view's first blank page");
    n.asked(Some("http://localhost:9/"), "");
    assert_eq!(swap(&n), Some("http://localhost:9/".into()), "the swap");
    assert_eq!(n.swapped_for("about:blank#x"), Some("http://localhost:9/".into()), "a blank page with a fragment");
    assert_eq!(n.swapped_for("http://localhost:9/"), None, "the page asked for committed");
    assert_eq!(n.swapped_for("https://other.example/"), None, "another page committed");
    n.commit("about:blank");
    assert_eq!(swap(&n), None, "the commit ended it");
    n.asked(Some("http://localhost:9/"), "");
    assert_eq!(swap(&n), Some("http://localhost:9/".into()), "over a blank page (Reload on the error page)");

    for real in ["about:blank", "about:blank#top", "about:blank?x", ""] {
        n.asked(Some(real), "");
        assert_eq!(swap(&n), None, "the browser asked for {real:?}");
    }

    n.asked(Some("http://localhost:9/"), "");
    n.asked(None, "");
    assert_eq!(swap(&n), None, "superseded by Back, Forward or Reload");
    n.asked(Some("http://localhost:8080/slow"), "");
    n.asked(Some("https://a.example/"), "");
    assert_eq!(swap(&n), Some("https://a.example/".into()), "superseded by another address of ours");

    n.asked(Some("http://localhost:9/"), "");
    n.cancel();
    assert_eq!(swap(&n), None, "the user's stop");
    n.asked(Some("https://a.example/moved"), "");
    n.failed("https://b.example/new-place");
    assert_eq!(swap(&n), None, "a failure after a redirect, at the redirected address");
    n.asked(Some("http://localhost:8080/slow"), "");
    n.failed("http://localhost:8080/slow");
    assert_eq!(swap(&n), None, "its own failure (a page's own navigation ended it)");
    n.asked(Some("http://localhost:9/"), "");
    n.failed("");
    assert_eq!(swap(&n), None, "a failure with no address");
    n.asked(Some("http://localhost:9/"), "");
    n.ended();
    assert_eq!(swap(&n), None, "the page's process ended");

    n.asked(Some("https://a.example/page#part"), "https://a.example/page");
    assert_eq!(swap(&n), None, "a same-document address (only a scroll)");
    n.asked(Some("https://a.example/page#other"), "https://a.example/page#part");
    assert_eq!(swap(&n), None, "another fragment of the page showing");
    n.asked(Some("https://a.example/page"), "https://a.example/page#part");
    assert_eq!(swap(&n), Some("https://a.example/page".into()), "no fragment: a load");
    n.asked(Some("https://a.example/other#part"), "https://a.example/page");
    assert_eq!(swap(&n), Some("https://a.example/other#part".into()), "another page's fragment: a load");
    for none in ["javascript:location='about:blank'", "data:text/html,x", "file:///tmp/a.html"] {
        n.asked(Some(none), "https://a.example/page");
        assert_eq!(swap(&n), None, "not a web address: {none}");
    }

    let mut popup = ViewNavigator::default();
    popup.user_started(Some("http://localhost:9/"));
    assert_eq!(swap(&popup), None, "a mark alone (a pop-up's window.open address) is no load of ours");
}
```

The engine's navigation hook can refuse a load the browser asked for and
report no failure (it cancels the navigation). That ends the blank-swap
record, in the address's standard form, so a later `about:blank` is not
read as WebKit's swap of that load. A refusal of another address leaves
the record: it is not the load asked for. This fails if a refused load
of ours is still taken for a swap, or if some other refusal ends it.

```rust
#[test]
fn a_refused_navigation_ends_the_blank_swap_record() {
    let swap = |n: &ViewNavigator| n.swapped_for("about:blank");
    let mut n = ViewNavigator::default();
    n.asked(Some("http://plain.example/"), "");
    n.refused("https://other.example/");
    assert_eq!(swap(&n), Some("http://plain.example/".into()), "another address refused leaves our load");
    n.refused("http://Plain.example/");
    assert_eq!(swap(&n), None, "the load we asked for, refused, with no failure");
    n.asked(Some("http://localhost:9/"), "");
    n.refused("http://localhost:9");
    assert_eq!(swap(&n), None, "the engine's form of the same address");
}
```

The bar shows the engine's URL before anything commits, but `about:blank`
as nothing. After a commit it shows the engine's URL only when that has the
committed page's origin and no load is under way; otherwise the committed
page. This fails if any of those conditions is dropped or inverted.

```rust
#[test]
fn the_address_shown_is_the_committed_page_or_its_own_change() {
    let mut n = ViewNavigator::default();
    assert_eq!(n.shown("about:blank", false), "");
    assert_eq!(n.shown("https://a.example/", true), "https://a.example/");
    n.commit("https://a.example/x");
    assert_eq!(n.shown("https://a.example/y", false), "https://a.example/y", "the page's own change");
    assert_eq!(n.shown("https://a.example/y", true), "https://a.example/x", "while a load is under way");
    assert_eq!(n.shown("https://b.example/", false), "https://a.example/x", "another origin");
}
```

## The file

These tests check `navigator.toml` version 7 (M6, the Human's ruling of
2026-11-24; D177, D44 and UB-P1 before it; W4's marks, the Human's ruling
of 2026-12-04): what the file holds survives
it, the selection, the focus and the splits with the rows and sections;
a link-made page's mark survives it at its address only;
nothing else is written; versions 1 to 5 are converted, their folders
becoming sections; what can be put right on reading is, and a damaged
file is reported; ids made after loading are new; and the file's text
changes exactly when what it holds does. Last, `NavigatorFile` reads and
saves the file in a temporary folder: keeping a damaged file aside,
writing only when the text changed, and a failed save. The integration
scenarios `navigator-writes`, `relaunch-rows` and `out-of-range-ids`
check the same through main.

### Fixtures

The navigator's sample above has ids the file refuses (`r1`, `p1`, `s1`),
so the file tests use their own items, every id of the form `valid_id`
accepts: a terminal row and a pair with a terminal on the right, loose,
then a section, `Local`, holding a pair, a single row and a row of three
(a web page, a terminal and a launcher). The ids are out of order and
skip, and the highest belongs to the section.

```rust
fn file_items() -> Vec<Item> {
    vec![
        loose(row("e1", page("e2", Kind::Terminal), None)),
        loose(row("e12", page("e8", Kind::Page), Some(page("e7", Kind::Terminal)))),
        section(
            "e30",
            "Local",
            vec![
                row("e3", page("e4", Kind::Page), Some(page("e5", Kind::Page))),
                row("e6", page("e9", Kind::Page), None),
                row_with("e20", vec![page("e17", Kind::Page), page("e18", Kind::Terminal), page("e19", Kind::Launcher)]),
            ],
        ),
    ]
}
```

`file_sample` is a navigator holding them.

```rust
fn file_sample() -> Navigator {
    Navigator::from_items(file_items())
}
```

`reload` writes a navigator to the file's text and reads it back, failing
with the text if it doesn't read.

```rust
fn reload(n: &Navigator) -> Navigator {
    Navigator::from_toml(&n.to_toml()).unwrap_or_else(|e| panic!("{e:?} reading\n{}", n.to_toml()))
}
```

`held` is what a navigator holds for the file: the items, each row
evenly split (`unsplit`: a split is kept until a restart, not over it,
D39), the pane, the frame and the trust switch, so two navigators hold the same when `held`
is the same. The selection and the focus aren't among them (D54).

```rust
fn unsplit(items: &[Item]) -> Vec<Item> {
    let mut items = items.to_vec();
    for item in &mut items {
        match item {
            Item::Row(r) => r.dividers.clear(),
            Item::Section(s) => s.rows.iter_mut().for_each(|r| r.dividers.clear()),
        }
    }
    items
}

type Held = (Vec<Item>, bool, Option<Frame>, bool);

fn held(n: &Navigator) -> Held {
    (unsplit(n.items()), n.pane(), n.frame(), n.trusted())
}
```

Every id in a navigator, pages, rows and sections together.

```rust
fn all_ids(n: &Navigator) -> HashSet<String> {
    n.items().iter().flat_map(Item::ids).cloned().collect()
}
```

`random_op` applies one random operation, drawn from every operation the
model has, with ids picked from the current list or unknown. Typed URLs
(`URLS`) include text that TOML has to escape, and an empty URL: a web
page with no address, as a pop-up's is before its first commit, must
survive the file as a web page, not come back a launcher (version 3). As
in the invariants test, the list is kept from growing past 12 rows by
closing.

```rust
const URLS: [&str; 6] = [
    "https://r.example/",
    "https://x/\"quoted\"\\back",
    "https://x/[[item]]",
    "line\nbreak",
    "https://x/\u{202e}rtl'''",
    "",
];
```

```rust
fn random_op(n: &mut Navigator, rng: &mut Lcg) {
    let rows = row_ids(n);
    let pages = all_page_ids(n);
    let sections = section_ids(n);
    let op = if rows.len() > 12 { 99 } else { rng.below(14) };
    match op {
        0 => {
            n.select(&pick(rng, &rows));
        }
        1 => n.click(rng.place()),
        2 => {
            if rng.below(2) == 0 {
                n.new_terminal();
            } else {
                n.new_launcher();
            }
        }
        3 => {
            n.typed(URLS[rng.below(URLS.len())]);
        }
        4 => {
            n.move_row(&pick(rng, &rows), rng.below(rows.len() + 2));
        }
        5 => {
            let p = pick(rng, &pages);
            let r = pick(rng, &rows);
            n.move_page(&p, &r, rng.place());
        }
        6 => {
            n.move_out(&pick(rng, &pages), rng.below(rows.len() + 2));
        }
        7 => {
            n.new_section(rng.below(4), URLS[rng.below(URLS.len())]);
        }
        8 => {
            let s = pick(rng, &sections);
            match rng.below(4) {
                0 => n.rename_section(&s, URLS[rng.below(URLS.len())]),
                1 => n.set_collapsed(&s, rng.below(2) == 0),
                2 => n.delete_section(&s),
                _ => n.move_section(&s, rng.below(4)),
            };
        }
        9 => {
            let section = pick_section(n, rng);
            n.move_row_to(&pick(rng, &rows), section.as_deref(), rng.below(4));
        }
        10 => {
            let section = pick_section(n, rng);
            n.move_out_to(&pick(rng, &pages), section.as_deref(), rng.below(4));
        }
        11 => {
            n.select_next(rng.below(2) == 0);
        }
        12 => {
            let k = n.shown().len();
            let edges = (1..k).map(|i| (i as f64 + rng.below(100) as f64 / 200.0 - 0.25) / k as f64).collect();
            n.set_split(edges);
        }
        _ => {
            n.close(&pick(rng, &pages));
        }
    }
}
```

### What the file holds survives it

The file sample, an empty navigator, a single new launcher and a single
terminal chosen from one each come back from the file with identical
items: ids, sections and pages, in order. Writing what was read gives the
same text again, so a navigator read from the file and not changed is
never found to differ from it. Nothing is selected after reading, whatever
was before (D54: every launch starts at the launcher). This fails if any
field is lost or changed on the way through the file, or a selection
comes back.

```rust
#[test]
fn hand_made_rows_survive_the_file() {
    let mut launcher = Navigator::new();
    launcher.new_launcher();
    let mut terminal = Navigator::new();
    terminal.new_terminal();
    for n in [file_sample(), Navigator::new(), launcher, terminal] {
        let again = reload(&n);
        assert_eq!(held(&again), held(&n));
        assert_eq!(again.selected(), None);
        assert_eq!(again.to_toml(), n.to_toml());
    }
}
```

The trust switch is kept as `trusted`, left out while it is off, so a
file that doesn't say, and one with the line taken out, starts
untrusted. A value that isn't true or false damages the file, as `pane`
does. This fails if the switch is written while off, lost on the way
through the file, or a bad value is read as trusted.

```rust
#[test]
fn the_trust_switch_is_kept_and_absent_means_untrusted() {
    let n = Navigator::new();
    assert!(!n.trusted());
    assert!(!n.to_toml().contains("trusted"), "{}", n.to_toml());
    let mut n = n;
    n.set_trusted(true);
    let text = n.to_toml();
    assert!(text.lines().any(|l| l == "trusted = true"), "{text}");
    let again = reload(&n);
    assert!(again.trusted());
    assert_eq!(held(&again), held(&n));
    n.set_trusted(false);
    assert!(!n.to_toml().contains("trusted"), "{}", n.to_toml());
    let stripped: String = text.lines().filter(|l| *l != "trusted = true").collect::<Vec<_>>().join("\n") + "\n";
    let gone = Navigator::from_toml(&stripped).unwrap_or_else(|d| panic!("{d:?}\n{stripped}"));
    assert!(!gone.trusted(), "absent means untrusted");
    let bad = text.replace("trusted = true", "trusted = \"yes\"");
    assert!(Navigator::from_toml(&bad).is_err(), "{bad}");
}
```

`VERSION_7` is a version-7 file as the browser writes it, the example
`ui.md` gives under "The file": a pair whose web page is zoomed, the pane
open, the window's frame, and a section holding a pair whose second page
was made from a Markdown page's link. `version_5` is the same file as
version 5 wrote it: no mark, and its own version.

```rust
const VERSION_7: &str = r#"version = 7
pane = true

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
"#;

fn version_5() -> String {
    VERSION_7.replacen("version = 7\n", "version = 5\n", 1).replace("link = \"markdown\"\n", "")
}
```

It is written, to the byte, by the navigator it describes with the marks
main holds (`to_toml_marked`): made with the operations, the row
selected, its terminal clicked and its split dragged, the page zoomed,
the pane opened, the frame set, and the plan's page noted as made from a
Markdown page's link. The selection, the focus and the split aren't
written. Read back (`read_toml`), it holds the same rows, zoom, pane and
frame, with nothing selected, nothing shown and the row evenly split
(the Human's rulings of 2026-11-24: every launch starts at the launcher,
D54; a split is kept until a restart, not over it, D39), gives back the
same marks, and writes the same text again. This fails if the format
drifts from what `ui.md` shows, if the zoom, the mark, the pane, the
frame or a section is lost or changed through the file, or if the
selection, the focus or the split is written or comes back.

```rust
#[test]
fn a_version_7_file_holds_the_rows_and_the_window_but_not_where_the_user_was() {
    let docs = Page { id: "e1".into(), title: "Docs".into(), url: "https://docs.example/".into(), kind: Kind::Page, zoom: None };
    let terminal = Page { id: "e3".into(), title: String::new(), url: String::new(), kind: Kind::Terminal, zoom: None };
    let notes = Page { id: "e5".into(), title: "Notes".into(), url: "http://localhost:5173/".into(), kind: Kind::Page, zoom: None };
    let plan_url = "file:///home/me/notes/plan.md";
    let plan = Page { id: "e7".into(), title: "Plan".into(), url: plan_url.into(), kind: Kind::Page, zoom: None };
    let mut n = Navigator::from_items(vec![
        loose(row("e2", docs, Some(terminal))),
        section("e4", "Work", vec![row("e6", notes, Some(plan))]),
    ]);
    assert!(n.select("e2"));
    n.click(1);
    assert!(n.set_split(vec![0.4]));
    assert!(n.set_zoom("e1", Some(1.25)));
    n.set_pane(true);
    n.set_frame(Frame { x: 40, y: 30, width: 1200, height: 800 });
    let marks = marks(&[("e7", plan_url, LinkFrom::Markdown)]);
    assert_eq!((n.selected(), n.split()), (Some("e2"), vec![0.4]), "control: selected, and split in memory");
    assert_eq!(n.to_toml_marked(&marks), VERSION_7);

    let (again, read) = Navigator::read_toml(VERSION_7).unwrap_or_else(|d| panic!("{d:?}"));
    assert_eq!(again.items(), unsplit(n.items()));
    assert_eq!(again.selected(), None, "nothing selected: the launcher (D54)");
    assert!(again.shown().is_empty() && again.focused_page().is_none(), "nothing shown or focused");
    assert!(again.rows()[0].dividers.is_empty(), "the row evenly split (D39)");
    assert_eq!(again.page("e1").unwrap().zoom, Some(1.25));
    assert_eq!(read, marks, "the mark, with its page's id and address");
    assert!(again.pane());
    assert_eq!(again.frame(), Some(Frame { x: 40, y: 30, width: 1200, height: 800 }));
    assert_eq!(again.to_toml_marked(&read), VERSION_7);
}
```

`marks` is main's `judged` for the tests: each page id with the address
noted and the kind of link.

```rust
fn marks(noted: &[(&str, &str, LinkFrom)]) -> Marks {
    noted.iter().map(|&(id, url, from)| (id.to_string(), (url.to_string(), from))).collect()
}
```

A version-7 file without `pane`, `[window]`, `zoom` and `link` reads with the
pane closed, no frame, every page at the default and no marks, and it
writes the same text again, holding none of them. This fails if a file
without those keys is refused or read with any of them set.

```rust
#[test]
fn a_version_7_file_without_the_pane_frame_zoom_and_marks_reads() {
    let text = VERSION_7
        .replace("pane = true\n\n[window]\nx = 40\ny = 30\nwidth = 1200\nheight = 800\n", "")
        .replace("zoom = 1.25\n", "")
        .replace("link = \"markdown\"\n", "");
    assert!(!text.contains("pane") && !text.contains("window") && !text.contains("zoom") && !text.contains("link"), "{text}");
    let (n, read) = Navigator::read_toml(&text).unwrap_or_else(|d| panic!("{d:?}\n{text}"));
    assert_eq!(n.rows().len(), 2);
    assert!(!n.pane());
    assert_eq!(n.frame(), None);
    assert!(n.rows().iter().flat_map(|r| &r.pages).all(|p| p.zoom.is_none()));
    assert!(read.is_empty());
    assert_eq!(n.to_toml(), text);
}
```

Each mark is written as its own value and read back as the kind of
link it stands for, `markdown` and `page`, on that page alone; a page
with no mark has no `link` key. A mark is written only while the page's
address is the one noted: the same page, gone elsewhere, is written with
none, and with it again at the noted address, as `judged` checks it
there. A terminal noted is not marked. This fails if a mark is written
for a page that doesn't carry one, if a mark outlives its address, or if
a mark reads back as the other kind.

```rust
#[test]
fn a_mark_is_written_for_its_page_at_its_address_and_reads_back() {
    let md = |id: &str, url: &str| Page { id: id.into(), title: String::new(), url: url.into(), kind: Kind::Page, zoom: None };
    let (a, b, c) = ("file:///n/a.md", "file:///n/b.md", "file:///n/c.md");
    let shell = Page { id: "e7".into(), title: String::new(), url: String::new(), kind: Kind::Terminal, zoom: None };
    let mut n = Navigator::from_items(vec![
        loose(row("e2", md("e1", a), Some(md("e3", b)))),
        loose(row("e5", md("e4", c), Some(shell))),
    ]);
    let noted = marks(&[("e1", a, LinkFrom::Markdown), ("e3", b, LinkFrom::Page), ("e7", "", LinkFrom::Markdown)]);
    let text = n.to_toml_marked(&noted);
    assert_eq!(text.matches("link = ").count(), 2, "only the two link-made pages are marked\n{text}");
    assert!(text.contains(&format!("url = \"{a}\"\nkind = \"page\"\nlink = \"markdown\"\n")), "{text}");
    assert!(text.contains(&format!("url = \"{b}\"\nkind = \"page\"\nlink = \"page\"\n")), "{text}");
    let (_, read) = Navigator::read_toml(&text).unwrap_or_else(|d| panic!("{d:?}\n{text}"));
    assert_eq!(read, marks(&[("e1", a, LinkFrom::Markdown), ("e3", b, LinkFrom::Page)]));

    assert!(n.set_url("e1", "file:///n/elsewhere.md"));
    let moved = n.to_toml_marked(&noted);
    assert_eq!(moved.matches("link = ").count(), 1, "gone elsewhere, the page has no mark\n{moved}");
    assert!(n.set_url("e1", a));
    assert_eq!(n.to_toml_marked(&noted), text, "back at the noted address, as `judged` checks it there");
}
```

A lane made from a local page's link opened behind to a file that is
neither Markdown nor a table (macOS) is marked `file`, and reads back as
such, so it is checked again as it loads after a restart (the review of
05aadb3). This fails if the new value doesn't round-trip.

```rust
#[test]
fn a_file_links_mark_reads_back() {
    let page = Page { id: "e1".into(), title: String::new(), url: "file:///s/z.html".into(), kind: Kind::Page, zoom: None };
    let n = Navigator::from_items(vec![loose(row("e2", page, None))]);
    let text = n.to_toml_marked(&marks(&[("e1", "file:///s/z.html", LinkFrom::File)]));
    assert!(text.contains("url = \"file:///s/z.html\"\nkind = \"page\"\nlink = \"file\"\n"), "{text}");
    let (_, read) = Navigator::read_toml(&text).unwrap_or_else(|d| panic!("{d:?}\n{text}"));
    assert_eq!(read, marks(&[("e1", "file:///s/z.html", LinkFrom::File)]));
}
```

A `link` value this build doesn't know is still a mark, checked as the
page opens by its address (the review of 36627c9): on a Markdown or a
table file's address, a Markdown page's link, which its viewer checks;
on any other, an HTML page's say, a file link, which main checks as the
lane loads (`open_page`, refused if its name now leads elsewhere:
`markdown::still_itself`). This fails if an unknown value on an HTML
lane reads as a mark only a viewer acts on.

```rust
#[test]
fn an_unknown_mark_is_checked_whatever_the_page() {
    let page = |id: &str, url: &str| format!("\n[[item.page]]\nid = \"{id}\"\ntitle = \"\"\nurl = \"{url}\"\nkind = \"page\"\nlink = \"mystery\"\n");
    let text = format!(
        "version = 6\n{}{}{}{}",
        item_toml("e2"),
        page("e1", "file:///s/z.html"),
        page("e3", "file:///s/n.md"),
        page("e4", "file:///s/t.csv"),
    );
    let (_, read) = Navigator::read_toml(&text).unwrap_or_else(|d| panic!("{d:?}\n{text}"));
    assert_eq!(
        read,
        marks(&[("e1", "file:///s/z.html", LinkFrom::File), ("e3", "file:///s/n.md", LinkFrom::Markdown), ("e4", "file:///s/t.csv", LinkFrom::Markdown)])
    );
}
```

A page whose repeated id is renewed on reading keeps its own mark,
under its new id, and the page that keeps the id has none. This fails
if the marks are paired with the pages by id before the renewal, or out
of order.

```rust
#[test]
fn a_renewed_page_keeps_its_own_mark() {
    let page = |id: &str, url: &str, link: &str| format!("\n[[item.page]]\nid = \"{id}\"\ntitle = \"\"\nurl = \"{url}\"\nkind = \"page\"\n{link}");
    let text = format!(
        "version = 7\n{}{}{}",
        item_toml("e1"),
        page("e9", "file:///n/a.md", ""),
        page("e9", "file:///n/b.md", "link = \"page\"\n"),
    );
    let (n, read) = Navigator::read_toml(&text).unwrap_or_else(|d| panic!("{d:?}\n{text}"));
    let renewed = n.rows()[0].pages[1].id.clone();
    assert_ne!(renewed, "e9", "control: the second e9 was renewed");
    assert_eq!(read, marks(&[(renewed.as_str(), "file:///n/b.md", LinkFrom::Page)]));
}
```

A file of an older version holds no marks: a version-5 file reads with
none, even one holding a `link` by hand, whatever its value, as does a
version-4 or a version-1 file, and each is written as version 7 at the
next save, without one. This fails if an older file is refused for a
`link`, or a mark is read from it.

```rust
#[test]
fn an_older_file_reads_with_no_marks_and_is_saved_as_version_7() {
    let plain = version_5();
    let plan = "url = \"file:///home/me/notes/plan.md\"\nkind = \"page\"\n";
    let marked_5 = |value: &str| plain.replacen(plan, &format!("{plan}link = {value}\n"), 1);
    let marked_4 = VERSION_4.replacen("kind = \"page\"\n", "kind = \"page\"\nlink = \"page\"\n", 1);
    let marked_1 = "version = 1\n[[entry]]\nid = \"e1\"\ntitle = \"\"\nurl = \"file:///n/a.md\"\nkind = \"page\"\nlink = \"markdown\"\n";
    assert_ne!(marked_4, VERSION_4, "control: the mark was put in by hand");
    for (what, text) in [
        ("version 5", plain.clone()),
        ("version 5, marked by hand", marked_5("\"markdown\"")),
        ("version 5, marked by hand with a bad value", marked_5("7")),
        ("version 4, marked by hand", marked_4),
        ("version 1, marked by hand", marked_1.to_string()),
    ] {
        assert!(what == "version 5" || text.contains("link = "), "{what}: control: marked\n{text}");
        let (n, read) = Navigator::read_toml(&text).unwrap_or_else(|d| panic!("{what}: {d:?}\n{text}"));
        assert!(read.is_empty(), "{what}: no marks");
        let saved = n.to_toml_marked(&read);
        assert!(saved.starts_with("version = 7\n") && !saved.contains("link"), "{what}: saved as version 7, unmarked\n{saved}");
    }
    let n = Navigator::from_toml(&plain).unwrap();
    assert_eq!(n.to_toml(), plain.replacen("version = 5\n", "version = 7\n", 1), "version 5's rows, as version 7");
}
```

A mark that isn't one of the two values, or isn't text, can't be
honoured as written, so it is read as the safer choice, a Markdown
page's link, checked as the page opens, and the rest of the file reads:
the file is not set aside. A mark on a page that isn't a web page is
dropped. This fails if a bad mark damages the file, is dropped, or is
read as a web page's link, or if a terminal's mark damages the file or
is kept.

```rust
#[test]
fn a_bad_mark_is_read_as_checked_and_a_terminals_is_dropped() {
    let good = "link = \"markdown\"\n";
    assert!(VERSION_7.contains(good));
    let plan = "file:///home/me/notes/plan.md";
    let checked = marks(&[("e7", plan, LinkFrom::Markdown)]);
    for bad in ["link = \"web\"\n", "link = \"Page\"\n", "link = \"\"\n", "link = 1\n", "link = true\n", "link = [\"page\"]\n", "link = { kind = \"page\" }\n"] {
        let text = VERSION_7.replace(good, bad);
        let (n, read) = Navigator::read_toml(&text).unwrap_or_else(|d| panic!("{bad}: {d:?}\n{text}"));
        assert_eq!(read, checked, "{bad}: checked, as a Markdown page's link");
        assert_eq!(n.rows().len(), 2, "{bad}: the rest reads");
        assert_eq!(n.to_toml_marked(&read), VERSION_7, "{bad}: written as the mark it was read as");
    }
    let on_terminal = VERSION_7.replace("kind = \"terminal\"\n", "kind = \"terminal\"\nlink = \"page\"\n");
    assert_ne!(on_terminal, VERSION_7, "control: the terminal was marked by hand");
    let (n, read) = Navigator::read_toml(&on_terminal).unwrap_or_else(|d| panic!("{d:?}\n{on_terminal}"));
    assert_eq!(read, checked, "the terminal's mark dropped, the page's kept");
    assert_eq!(n.to_toml_marked(&read), VERSION_7);
}
```

A `[window]` that isn't a frame is no frame, and the rest of the file
reads as written: a size below zero, a fractional place, a missing size,
an unknown key, a table that isn't one. A good one is kept. This fails if
a bad frame makes the file damaged or is kept, or a good one is lost.

```rust
#[test]
fn a_bad_frame_is_no_frame() {
    let good = "[window]\nx = 40\ny = 30\nwidth = 1200\nheight = 800\n";
    assert!(VERSION_7.contains(good));
    for (what, window, kept) in [
        ("good", good.to_string(), true),
        ("a negative width", good.replace("width = 1200", "width = -1200"), false),
        ("a fractional x", good.replace("x = 40", "x = 40.5"), false),
        ("no height", good.replace("height = 800\n", ""), false),
        ("an unknown key", good.replace("height = 800\n", "height = 800\ndepth = 3\n"), false),
        ("a string", good.replace("x = 40", "x = \"40\""), false),
        ("a negative place", good.replace("x = 40", "x = -1600"), true),
    ] {
        let text = VERSION_7.replace(good, &window);
        let n = Navigator::from_toml(&text).unwrap_or_else(|d| panic!("{what}: {d:?}\n{text}"));
        assert_eq!(n.frame().is_some(), kept, "{what}");
        assert_eq!(n.rows().len(), 2, "{what}: the rest reads");
        assert!(n.pane(), "{what}: the rest reads");
    }
    let not_a_table = VERSION_7.replace(good, "").replace("pane = true\n", "pane = true\nwindow = 5\n");
    assert_eq!(Navigator::from_toml(&not_a_table).unwrap().frame(), None, "a window that isn't a table");
}
```

Where the user is never changes the file: selecting a row, clicking a
page in it and dragging its split, read from the file, write the same
text as before; and a row chosen after reading is shown as any row is,
focused on its first page and evenly split. So main, which saves only
changed text, writes nothing for them. This fails if the selection, the
focus or a split reaches the file, or a row read can't be chosen.

```rust
#[test]
fn where_the_user_is_never_changes_the_file() {
    let (mut n, marks) = Navigator::read_toml(VERSION_7).unwrap();
    assert!(n.select("e6"));
    assert_eq!(n.to_toml_marked(&marks), VERSION_7, "a selection");
    assert!(n.select("e2"));
    assert_eq!((n.shown(), focused(&n)), (vec!["e1".to_string(), "e3".to_string()], Some("e1".to_string())), "shown as any row is");
    assert_eq!(n.split(), equal_edges(2), "evenly split");
    n.click(1);
    assert_eq!(n.to_toml_marked(&marks), VERSION_7, "a focus");
    assert!(n.set_split(vec![0.3]));
    assert_eq!(n.split(), [0.3], "control: the split is the row's in memory");
    assert_eq!(n.to_toml_marked(&marks), VERSION_7, "a split");
}
```

The launcher is written with its own kind (UB-P1): a version-7 loose row
whose one page is `kind = "launcher"` with an empty `url` and `title`,
and it reads back as the launcher. This fails if
the launcher is written as a web page, or with any other key or value, or
in any other version or shape.

```rust
#[test]
fn the_launcher_is_written_with_its_own_kind() {
    let mut n = Navigator::new();
    let id = n.new_launcher();
    let row = n.selected().unwrap().to_string();
    let text = n.to_toml();
    let want = format!(
        "version = 7\n\n[[item]]\nkind = \"row\"\nid = \"{row}\"\n\n[[item.page]]\nid = \"{id}\"\ntitle = \"\"\nurl = \"\"\nkind = \"launcher\"\n"
    );
    assert_eq!(text, want);
    assert!(reload(&n).page(&id).unwrap().is_launcher());
}
```

A file written before the launcher had a kind of its own, version 1 or 2,
held it as a web page with no address: `kind = "page"` with an empty
`url`. Such a page still reads as the launcher, on either side of a
version-2 row and in a version-1 file alike, and is written back, in
version 7, with the launcher's kind; a page with an address, read beside
it, stays a web page. This fails if an old file's launcher reads back as a
web page with no address, if a right-hand page is left out, or if the rule
takes a page that has an address.

```rust
#[test]
fn an_old_files_page_with_no_address_reads_as_the_launcher() {
    let no_address = |table: &str, id: &str| page_toml(table, id, "page").replace(&format!("url = \"https://{id}.example/\""), "url = \"\"");
    let v2 = format!(
        "version = 2\n{}{}{}{}{}{}",
        row_toml("e1"),
        no_address("row.left", "e2"),
        row_toml("e3"),
        page_toml("row.left", "e4", "page"),
        row_toml("e5"),
        page_toml("row.left", "e6", "page") + &no_address("row.right", "e7"),
    );
    assert_eq!(v2.matches("url = \"\"").count(), 2, "control: the old launchers have no address\n{v2}");
    let n = Navigator::from_toml(&v2).unwrap_or_else(|d| panic!("{d:?}\n{v2}"));
    assert!(n.page("e2").unwrap().is_launcher(), "the old launcher");
    assert!(n.page("e7").unwrap().is_launcher(), "the old launcher on a row's right");
    assert!(!n.page("e4").unwrap().is_launcher(), "a page with an address");
    assert!(!n.page("e6").unwrap().is_launcher(), "a page with an address, beside an old launcher");
    let text = n.to_toml();
    assert!(text.starts_with("version = 7\n"), "{text}");
    assert_eq!(text.matches("kind = \"launcher\"").count(), 2, "written back with their own kind\n{text}");
    let again = Navigator::from_toml(&text).unwrap();
    assert!(again.page("e2").unwrap().is_launcher() && again.page("e7").unwrap().is_launcher());

    let v1 = "version = 1\n[[entry]]\nid = \"e1\"\ntitle = \"\"\nkind = \"page\"\n\
              [[entry]]\nid = \"e2\"\ntitle = \"x\"\nurl = \"https://x.example/\"\nkind = \"page\"\n";
    let n = Navigator::from_toml(v1).unwrap();
    assert!(n.page("e1").unwrap().is_launcher(), "a version-1 page with no address");
    assert!(!n.page("e2").unwrap().is_launcher());
    assert_eq!(n.to_toml().matches("kind = \"launcher\"").count(), 1);
}
```

Titles, URLs and sections' names holding quotes, backslashes, line
breaks, TOML syntax, control characters and bidirectional marks survive
too. This fails if any of that text is written unescaped, so the file
reads back otherwise or not at all.

```rust
#[test]
fn hostile_text_survives_the_file() {
    for t in ["\"quoted\" \\ back", "line\nbreak", "[[item]]", "[item.row]", "[[item.row.page]]", "nul\u{0}esc\u{1b}", "'''", "\u{202e}rtl", "crlf\r\nx", "kind = \"page\""] {
        let mut items = file_items();
        let Item::Section(local) = &mut items[2] else { panic!("the sample's section") };
        local.name = t.to_string();
        local.rows[0].pages[0].title = t.to_string();
        local.rows[0].pages[1].url = format!("https://x/{t}");
        local.rows[2].pages[2].title = t.to_string();
        row_in(&mut items, "e12").pages[1].title = t.to_string();
        let n = Navigator::from_items(items);
        assert_eq!(reload(&n).items(), n.items(), "{t:?}");
    }
}
```

Every navigator a fixed-seed sequence of random operations passes through,
starting empty and starting from the file sample, survives the file
holding the same but its splits, with nothing selected, and writes the
same text after reading. This fails on any reachable navigator that the
file doesn't carry whole, such as one whose ids `from_toml` would refuse
or renew, or a name it would cut.

```rust
#[test]
fn rows_made_by_random_operations_survive_the_file() {
    for (seed, start) in [(0x7e57_f11e_u64, Navigator::new()), (0xf11e_0002, file_sample())] {
        let mut rng = Lcg(seed);
        let mut n = start;
        for step in 1..=2000 {
            random_op(&mut n, &mut rng);
            let again = reload(&n);
            assert_eq!(held(&again), held(&n), "step {step}");
            assert_eq!(again.selected(), None, "step {step}");
            assert_eq!(again.to_toml(), n.to_toml(), "step {step}");
        }
    }
}
```

From version 3 on, a web page with no address is a web page. Pop-ups'
pages saved before their first commit (`window.open()`), one alone in a
row and one beside a page with an address, read back as written, kind and
all, and write the same text again; so do hand-written version-3,
version-4 and version-5 rows holding one. This fails if the old files'
rule (`old_launchers`) is applied from version 3 on.

```rust
#[test]
fn a_page_with_no_address_stays_a_page_from_version_3_on() {
    let mut n = Navigator::new();
    let opener = n.typed("https://a.example/");
    let opener_row = n.selected().unwrap().to_string();
    let (left, right) = (n.ids().take(), n.ids().take());
    assert!(n.open_after(&opener, left.clone(), ""));
    assert!(n.open_after(&opener, right.clone(), ""));
    assert!(n.move_page(&right, &opener_row, 1));
    let text = n.to_toml();
    assert!(text.starts_with("version = 7\n"), "{text}");
    assert_eq!(text.matches("url = \"\"\nkind = \"page\"").count(), 2, "control: both written as web pages\n{text}");
    let again = reload(&n);
    assert_eq!(again.items(), n.items(), "read back as written");
    for id in [&left, &right] {
        assert!(!again.page(id).unwrap().is_launcher(), "{id}");
    }
    assert_eq!(again.to_toml(), text);

    let empty = |text: String| text.replace("url = \"https://e2.example/\"", "url = \"\"");
    for by_hand in [
        empty(format!("version = 3\n{}{}", row_toml("e1"), page_toml("row.left", "e2", "page"))),
        empty(format!("version = 4\n{}{}", row_toml("e1"), page_toml("[row.page]", "e2", "page"))),
        empty(format!("version = 5\n{}{}", item_toml("e1"), page_toml("[item.page]", "e2", "page"))),
    ] {
        let n = Navigator::from_toml(&by_hand).unwrap_or_else(|d| panic!("{d:?}\n{by_hand}"));
        assert_eq!(n.page("e2").map(|p| (p.kind, p.url.as_str())), Some((Kind::Page, "")), "{by_hand}");
    }
}
```

### Nothing else is written

`assert_only_current` checks that a file's text is version 7, first, and holds
only the keys version 7 writes for converted rows: `version`, `item`
and, when the switch is on, `trusted`
at the top; `kind`, `id` and `page` in a row item, and `kind`, `id`,
`name`, `collapsed` and `row` in a section; `id` and `page` in a
section's row; `page` a list of one to three pages, and `id`,
`title`, `url` and `kind` in a page. It reads the text as TOML, so it
doesn't depend on how the writer lays it out. The conversion tests below
use it.

```rust
fn assert_only_current(text: &str) {
    assert!(text.starts_with("version = 7\n"), "{text}");
    let file: toml::Table = toml::from_str(text).unwrap();
    let only = |t: &toml::Table, allowed: &[&str], required: &[&str], what: &str| {
        for k in t.keys() {
            assert!(allowed.contains(&k.as_str()), "{what} holds {k:?}:\n{text}");
        }
        for k in required {
            assert!(t.contains_key(*k), "{what} lacks {k:?}:\n{text}");
        }
    };
    let row = |r: &toml::Table, allowed: &[&str], required: &[&str]| {
        only(r, allowed, required, "a row");
        let pages = r["page"].as_array().expect("a row's pages are a list");
        assert!((1..=3).contains(&pages.len()), "a row of {} pages:\n{text}", pages.len());
        for p in pages {
            only(p.as_table().expect("a page is a table"), &["id", "title", "url", "kind"], &["id", "title", "url", "kind"], "a page");
        }
    };
    only(&file, &["version", "item", "trusted"], &["version"], "the file");
    assert_eq!(file["version"].as_integer(), Some(i64::from(FORMAT_VERSION)));
    let Some(items) = file.get("item") else { return };
    for i in items.as_array().expect("item is an array") {
        let i = i.as_table().expect("an item is a table");
        match i["kind"].as_str() {
            Some("row") => row(i, &["kind", "id", "page"], &["kind", "id", "page"]),
            Some("section") => {
                only(i, &["kind", "id", "name", "collapsed", "row"], &["kind", "id", "name", "collapsed"], "a section");
                for r in i.get("row").and_then(|r| r.as_array()).into_iter().flatten() {
                    row(r.as_table().expect("a row is a table"), &["id", "page"], &["id", "page"]);
                }
            }
            other => panic!("an item of kind {other:?}:\n{text}"),
        }
    }
}
```

### Older files are converted

`VERSION_1` is a version-1 file in the format of D31: a terminal with no URL
and no folder, a page in a folder, and a page at the top level, with ids
that skip.

```rust
const VERSION_1: &str = r#"
version = 1

[[entry]]
id = "e1"
title = "Terminal"
kind = "terminal"

[[entry]]
id = "e2"
title = "Notes app"
url = "http://localhost:5173/"
kind = "page"
folder = "Local"

[[entry]]
id = "e5"
title = "Docs"
url = "https://docs.example/"
kind = "page"
"#;
```

It reads as one row per entry, each entry the row's one page, keeping the
entry's id, title, URL and kind, in the entries' order; the entry with a
folder is a row of a section of that name, where the entry was, and the
others are loose rows. The expected values are written out by hand.
Nothing is selected. This fails if the conversion drops or moves a field,
the defaults for a missing URL or folder change, or a folder doesn't
become a section in its place.

```rust
#[test]
fn a_version_1_file_reads_as_one_row_per_entry() {
    let n = Navigator::from_toml(VERSION_1).unwrap();
    assert_eq!(n.selected(), None);
    let expected = [
        ("e1", "Terminal", "", Kind::Terminal, None),
        ("e2", "Notes app", "http://localhost:5173/", Kind::Page, Some("Local")),
        ("e5", "Docs", "https://docs.example/", Kind::Page, None),
    ];
    assert_eq!(n.rows().len(), expected.len());
    for (r, (id, title, url, kind, name)) in n.rows().iter().zip(expected) {
        assert_eq!(r.pages, [Page { id: id.into(), title: title.into(), url: url.into(), kind, zoom: None }]);
        let section = n.items().iter().find(|i| i.rows().iter().any(|x| x.id == r.id)).and_then(|i| match i {
            Item::Section(s) => Some(s.name.as_str()),
            Item::Row(_) => None,
        });
        assert_eq!(section, name, "{id}");
    }
    assert_eq!(n.items().len(), 3, "the section is where its one row was");
}
```

Each converted row and section gets a fresh id: one the file accepts,
unique among them all, and not any page's id. A version-1 file with no
entries is an empty navigator. This fails if the rows or sections get
their ids before `from_items` has counted the page ids.

```rust
#[test]
fn converted_rows_get_fresh_ids() {
    let n = Navigator::from_toml(VERSION_1).unwrap();
    assert_ids_unique(&n);
    let pages: HashSet<String> = all_page_ids(&n).into_iter().collect();
    for r in row_ids(&n).into_iter().chain(section_ids(&n)) {
        assert!(valid_id(&r), "{r}");
        assert!(!pages.contains(&r), "id {r} is a page's");
    }
    assert!(Navigator::from_toml("version = 1").unwrap().rows().is_empty());
    let n = Navigator::from_toml(VERSION_2).unwrap();
    let ids = section_ids(&n);
    assert_eq!(ids.len(), 1);
    assert!(valid_id(&ids[0]) && !["e1", "e2", "e3", "e4", "e5"].contains(&ids[0].as_str()), "{ids:?}");
}
```

Saving a converted file, version 1, 2, 3 or 4, writes version 7, which
reads back to the same items, ids included, and writes the same text
again. This fails if a converted navigator is written in any other form.

```rust
#[test]
fn a_converted_file_is_saved_as_version_7() {
    for old in [VERSION_1, VERSION_2, VERSION_3, VERSION_4] {
        let n = Navigator::from_toml(old).unwrap();
        let text = n.to_toml();
        assert_only_current(&text);
        let again = Navigator::from_toml(&text).unwrap();
        assert_eq!(again.items(), n.items());
        assert_eq!(again.to_toml(), text);
    }
}
```

`page_toml`, `row_toml` and `item_toml` write a page's table, an older
file's row header and a version-5 row's header, the pieces the files
below are built from.

```rust
fn page_toml(table: &str, id: &str, kind: &str) -> String {
    format!("[{table}]\nid = \"{id}\"\ntitle = \"t {id}\"\nurl = \"https://{id}.example/\"\nkind = \"{kind}\"\n")
}
```

```rust
fn row_toml(id: &str) -> String {
    format!("[[row]]\nid = \"{id}\"\nfolder = \"\"\n")
}
```

```rust
fn item_toml(id: &str) -> String {
    format!("[[item]]\nkind = \"row\"\nid = \"{id}\"\n")
}
```

`VERSION_2` is a version-2 file written by hand in the shape D44 gives.

```rust
const VERSION_2: &str = r#"version = 2

[[row]]
id = "e1"
folder = ""

[row.left]
id = "e2"
title = "Terminal"
url = ""
kind = "terminal"

[[row]]
id = "e3"
folder = "Local"

[row.left]
id = "e4"
title = "Notes app"
url = "http://localhost:5173/"
kind = "page"

[row.right]
id = "e5"
title = "Docs"
url = "https://docs.example/"
kind = "page"
"#;
```

It reads to the rows it describes, the second in a section named for its
folder, and so does a file built from the pieces above, so each damaged
variant below differs from a good file only by its damage. A version-2
row's `left` page is the row's first, and its `right` page its second
(D177's conversion). This fails if the format drifts from D44's shape, or
the conversion swaps or loses a page, and it is the positive control for
the damaged files.

```rust
#[test]
fn a_hand_written_version_2_file_reads() {
    let n = Navigator::from_toml(VERSION_2).unwrap();
    assert_eq!(n.selected(), None);
    let p = |id: &str, title: &str, url: &str, kind| Page { id: id.into(), title: title.into(), url: url.into(), kind, zoom: None };
    let local = section_ids(&n).pop().expect("a section for the folder");
    assert_eq!(
        n.items(),
        [
            loose(row("e1", p("e2", "Terminal", "", Kind::Terminal), None)),
            section(
                &local,
                "Local",
                vec![row(
                    "e3",
                    p("e4", "Notes app", "http://localhost:5173/", Kind::Page),
                    Some(p("e5", "Docs", "https://docs.example/", Kind::Page))
                )]
            ),
        ]
    );
    let built = format!("version = 2\n{}{}", row_toml("e1"), page_toml("row.left", "e2", "page"));
    assert_eq!(Navigator::from_toml(&built).unwrap().rows().len(), 1);
    assert!(Navigator::from_toml("version = 2").unwrap().rows().is_empty());
}
```

`VERSION_3` is a version-3 file, as the browser wrote one before rows of
three (UB-P1): version 2's shape, with the launcher's own kind. It holds a
pair whose right page is the launcher, and a terminal alone in a folder.

```rust
const VERSION_3: &str = r#"version = 3

[[row]]
id = "e1"
folder = ""

[row.left]
id = "e2"
title = "Docs"
url = "https://docs.example/"
kind = "page"

[row.right]
id = "e3"
title = ""
url = ""
kind = "launcher"

[[row]]
id = "e5"
folder = "Local"

[row.left]
id = "e4"
title = "Terminal"
url = ""
kind = "terminal"
"#;
```

It reads as the rows it describes (D177's conversion): each row keeps its
id, its `left` page first and its `right` page second, kinds as written,
the folder's row in a section named for it, with the next id, and nothing
selected. Saved, it is written as version 7, in exactly this text. This
fails if a version-3 file is refused, its pages are swapped or lost, or it
is written back in an old shape.

```rust
#[test]
fn a_version_3_file_is_converted_to_version_7() {
    let n = Navigator::from_toml(VERSION_3).unwrap_or_else(|d| panic!("{d:?}"));
    assert_eq!(n.selected(), None);
    let p = |id: &str, title: &str, url: &str, kind| Page { id: id.into(), title: title.into(), url: url.into(), kind, zoom: None };
    assert_eq!(
        n.items(),
        [
            loose(row("e1", p("e2", "Docs", "https://docs.example/", Kind::Page), Some(p("e3", "", "", Kind::Launcher)))),
            section("e6", "Local", vec![row("e5", p("e4", "Terminal", "", Kind::Terminal), None)]),
        ]
    );
    let page = |table: &str, id: &str, title: &str, url: &str, kind: &str| {
        format!("\n[[{table}]]\nid = \"{id}\"\ntitle = \"{title}\"\nurl = \"{url}\"\nkind = \"{kind}\"\n")
    };
    let want = format!(
        "version = 7\n\n[[item]]\nkind = \"row\"\nid = \"e1\"\n{}{}\n[[item]]\nkind = \"section\"\nid = \"e6\"\nname = \"Local\"\ncollapsed = false\n\n[[item.row]]\nid = \"e5\"\n{}",
        page("item.page", "e2", "Docs", "https://docs.example/", "page"),
        page("item.page", "e3", "", "", "launcher"),
        page("item.row.page", "e4", "Terminal", "", "terminal"),
    );
    assert_eq!(n.to_toml(), want);
}
```

`VERSION_4` is a version-4 file written by hand: a row of three, in a
folder, then a loose row.

```rust
const VERSION_4: &str = r#"version = 4

[[row]]
id = "e1"
folder = "Local"

[[row.page]]
id = "e2"
title = "Notes app"
url = "http://localhost:5173/"
kind = "page"

[[row.page]]
id = "e3"
title = "Docs"
url = "https://docs.example/"
kind = "page"

[[row.page]]
id = "e4"
title = "Terminal"
url = ""
kind = "terminal"

[[row]]
id = "e5"
folder = ""

[[row.page]]
id = "e6"
title = ""
url = ""
kind = "launcher"
"#;
```

It reads as the rows it describes, the pages in the file's order: the
folder's row first, in a section where it was, then the loose row (no
longer put first, as PN19's grouping did: the file's order is kept). This
fails if a row of three is refused, reordered or cut short, or the
section isn't where its row was.

```rust
#[test]
fn a_hand_written_version_4_file_reads_rows_of_three() {
    let n = Navigator::from_toml(VERSION_4).unwrap_or_else(|d| panic!("{d:?}"));
    let p = |id: &str, title: &str, url: &str, kind| Page { id: id.into(), title: title.into(), url: url.into(), kind, zoom: None };
    assert_eq!(
        n.items(),
        [
            section(
                "e7",
                "Local",
                vec![row_with(
                    "e1",
                    vec![
                        p("e2", "Notes app", "http://localhost:5173/", Kind::Page),
                        p("e3", "Docs", "https://docs.example/", Kind::Page),
                        p("e4", "Terminal", "", Kind::Terminal),
                    ]
                )]
            ),
            loose(row("e5", p("e6", "", "", Kind::Launcher), None)),
        ]
    );
    assert_only_current(&n.to_toml());
}
```

Folders interleaved in an older file (one written by hand, or by a build
from before PN19's order) become one section per folder, in the order the
folders first appear, each where its first row was and holding every row
of its folder in the file's order; a folder of only spaces, empty once
bounded as a name, is loose rows. The next save writes them so, and two
folders whose names differ become two sections. This holds for version 4
and for a converted version-1 file. This fails if a folder's rows are
split over two sections, or a section is put elsewhere than its first
row.

```rust
#[test]
fn interleaved_folders_become_one_section_each_where_they_first_appear() {
    let pieces = [("e1", ""), ("e3", "A"), ("e5", "   "), ("e7", "B"), ("e10", "A"), ("e12", "")];
    let mut text = "version = 4\n".to_string();
    for (n, (row, folder)) in pieces.iter().enumerate() {
        text += &format!("[[row]]\nid = \"{row}\"\nfolder = \"{folder}\"\n");
        text += &page_toml("[row.page]", &format!("e{}", 100 + n), "page");
    }
    let n = Navigator::from_toml(&text).unwrap_or_else(|d| panic!("{d:?}\n{text}"));
    let shape: Vec<(String, Vec<String>)> = n
        .items()
        .iter()
        .map(|i| match i {
            Item::Row(r) => (String::new(), vec![r.id.clone()]),
            Item::Section(s) => (s.name.clone(), s.rows.iter().map(|r| r.id.clone()).collect()),
        })
        .collect();
    let want: Vec<(String, Vec<String>)> = [("", vec!["e1"]), ("A", vec!["e3", "e10"]), ("", vec!["e5"]), ("B", vec!["e7"]), ("", vec!["e12"])]
        .into_iter()
        .map(|(s, r)| (s.to_string(), r.into_iter().map(String::from).collect()))
        .collect();
    assert_eq!(shape, want);
    assert_eq!(reload(&n).items(), n.items(), "the sections are what is saved");

    let v1 = "version = 1\n[[entry]]\nid = \"e1\"\ntitle = \"a\"\nkind = \"page\"\nfolder = \"A\"\n\
              [[entry]]\nid = \"e2\"\ntitle = \"b\"\nkind = \"page\"\n\
              [[entry]]\nid = \"e3\"\ntitle = \"c\"\nkind = \"page\"\nfolder = \"A\"\n";
    let n = Navigator::from_toml(v1).unwrap();
    assert_eq!(n.items().len(), 2, "the folder's two rows in one section, then the loose row");
    assert_eq!(n.items()[0].rows().iter().map(|r| r.pages[0].id.as_str()).collect::<Vec<_>>(), ["e1", "e3"]);
}
```

### What can be put right on reading is

A version-5 file written before the Human's rulings of 2026-11-24 may
hold `selected` and `focused` at the top and `dividers` in a row. They
are ignored, whatever they hold: a row and its page, names of nothing,
a section's id, a number, a list, text, or a split good, of the wrong
length, out of order or not a number. Each such file reads with nothing
selected and every row evenly split, holds the rows `version_5` holds,
and writes them, as version 7, without them. This fails if one of these keys
damages the file, is kept, or is written again.

```rust
#[test]
fn an_earlier_version_5_files_selection_focus_and_splits_are_ignored() {
    let row = "[[item]]\nkind = \"row\"\nid = \"e2\"\n";
    let section_row = "[[item.row]]\nid = \"e6\"\n";
    let five = version_5();
    assert!(five.contains(row) && five.contains(section_row));
    let want = Navigator::from_toml(&five).unwrap();
    for (selected, focused) in [
        ("\"e2\"", "\"e3\""),
        ("\"e6\"", "\"e9\""),
        ("\"e9\"", "\"e1\""),
        ("\"e4\"", "\"e5\""),
        ("1", "[\"e2\"]"),
        ("true", "{ id = \"e3\" }"),
    ] {
        for dividers in ["[0.4]", "[0.2, 0.7]", "[0.7, 0.2]", "[nan]", "[1.5]", "\"0.5\"", "[]"] {
            let text = five
                .replacen("version = 5\n", &format!("version = 5\nselected = {selected}\nfocused = {focused}\n"), 1)
                .replace(row, &format!("{row}dividers = {dividers}\n"))
                .replace(section_row, &format!("{section_row}dividers = {dividers}\n"));
            let what = format!("selected {selected}, focused {focused}, dividers {dividers}");
            let n = Navigator::from_toml(&text).unwrap_or_else(|d| panic!("{what}: {d:?}\n{text}"));
            assert_eq!(n.selected(), None, "{what}: nothing selected (D54)");
            assert!(n.shown().is_empty(), "{what}: nothing shown");
            assert!(n.rows().iter().all(|r| r.dividers.is_empty()), "{what}: every row evenly split (D39)");
            assert_eq!(n.items(), want.items(), "{what}: the rows as written");
            assert_eq!((n.pane(), n.frame()), (want.pane(), want.frame()), "{what}: the pane and the frame as written");
            assert_eq!(n.to_toml(), five.replacen("version = 5\n", "version = 7\n", 1), "{what}: written without them");
        }
    }
}
```

An id repeated in a version-5 file, of a page, a row or a section, or
shared between them, is renewed: its first holder keeps it, and each later
one gets a new id, one no other holder has and the file can continue
from. A section's name longer than a
title is cut as one is. Each such file reads, holding every page. This
fails if a repeated id makes the file damaged, or is left repeated.

```rust
#[test]
fn repeated_ids_are_renewed_on_reading() {
    let pages = |a: &str, b: &str| format!("{}{}", page_toml("[item.page]", a, "page"), page_toml("[item.page]", b, "page"));
    let section = |id: &str, row: &str, page: &str| {
        format!("[[item]]\nkind = \"section\"\nid = \"{id}\"\nname = \"{}\"\n[[item.row]]\nid = \"{row}\"\n{}", "n".repeat(MAX_TITLE_CHARS + 9), page_toml("[item.row.page]", page, "page"))
    };
    let cases = [
        ("a page in a row", format!("version = 5\n{}{}", item_toml("e1"), pages("e2", "e2"))),
        ("a page across rows", format!("version = 5\n{}{}{}{}", item_toml("e1"), pages("e2", "e3"), item_toml("e4"), pages("e5", "e2"))),
        ("a row", format!("version = 5\n{}{}{}{}", item_toml("e1"), pages("e2", "e3"), item_toml("e1"), pages("e5", "e6"))),
        ("a row and a page", format!("version = 5\n{}{}", item_toml("e1"), pages("e1", "e3"))),
        ("a section and a row", format!("version = 5\n{}{}{}", item_toml("e1"), pages("e2", "e3"), section("e1", "e5", "e6"))),
        ("in a section", format!("version = 5\n{}{}{}", item_toml("e1"), pages("e2", "e3"), section("e4", "e1", "e3"))),
    ];
    for (what, text) in cases {
        let n = Navigator::from_toml(&text).unwrap_or_else(|d| panic!("{what}: {d:?}\n{text}"));
        assert_ids_unique(&n);
        assert!(all_ids(&n).iter().all(|id| valid_id(id)), "{what}: {:?}", all_ids(&n));
        assert_eq!(n.rows().iter().map(|r| r.pages.len()).sum::<usize>(), text.matches("[[item.page]]").count() + text.matches("[[item.row.page]]").count(), "{what}: every page kept");
        assert!(n.items().iter().all(|i| !matches!(i, Item::Section(s) if s.name.chars().count() > MAX_TITLE_CHARS)), "{what}: the name is bounded");
        assert!(Navigator::from_toml(&n.to_toml()).is_ok_and(|again| again.items() == n.items()), "{what}: it saves and reads again as it is");
    }
}
```

### A damaged file is reported

Each of these is reported as damaged, with a reason: text that isn't TOML;
an unknown, missing or mistyped version; an unknown key at the top, in a row
or in a page, the selection, focus and divider among them; a bad kind; a
repeated page or row id; an id `valid_id` refuses, for a row or a page; a
row with a right page and no left, or with none; a third page, as another
key or as a list of pages; a page that isn't a table; version-1 text
that is itself damaged or holds rows; in version 4 (D177), a row of
no pages or of four, a row's pages as one table instead of a list, a
`left` or `right` page in it, the focus or the dividers saved, and the
version-2 checks again (keys, kinds, repeated and bad ids) on rows of
three; version 4's list of pages in a version-2 or version-3 file; and in
version 5, an unknown key at the top, in an item, a section, a section's
row or a page, a `folder`, an item of another kind or of none, a section
in a section, a section with no name, a row of no pages or of four, an id `valid_id` refuses for a
page, a row or a section, and version 4's rows. The "left as a list" case
writes `[[row.left]]` twice, an array of two pages where one table is
expected; it is valid TOML, so only the format refuses it. This fails if
any of these is read as rows, or refused with no reason.

```rust
#[test]
fn damaged_files_are_reported() {
    let v2 = |body: String| format!("version = 2\n{body}");
    let v4 = |body: String| format!("version = 4\n{body}");
    let v5 = |body: String| format!("version = 5\n{body}");
    let row3 = |row: &str, a: &str, b: &str, c: &str| {
        format!("{}{}{}{}", row_toml(row), page_toml("[row.page]", a, "page"), page_toml("[row.page]", b, "terminal"), page_toml("[row.page]", c, "page"))
    };
    let one = |row: &str, left: &str, kind: &str| format!("{}{}", row_toml(row), page_toml("row.left", left, kind));
    let pair = |row: &str, left: &str, right: &str| format!("{}{}", one(row, left, "page"), page_toml("row.right", right, "page"));
    let item = |row: &str, page: &str| format!("{}{}", item_toml(row), page_toml("[item.page]", page, "page"));
    let section = |id: &str, extra: &str| format!("[[item]]\nkind = \"section\"\nid = \"{id}\"\nname = \"S\"\n{extra}");
    let mut cases: Vec<(&str, String)> = vec![
        ("not TOML", "not toml at all [".into()),
        ("broken table", v2("[[row]\nid = \"e1\"\n".into())),
        ("empty text", String::new()),
        ("version 8", v2(String::new()).replace("version = 2", "version = 8")),
        ("version 0", "version = 0".into()),
        ("version -1", "version = -1".into()),
        ("version as text", "version = \"2\"".into()),
        ("no version", one("e1", "e2", "page")),
        ("unknown top key", format!("surprise = 1\n{}", v2(one("e1", "e2", "page")))),
        ("selection", format!("selected = \"e1\"\n{}", v2(one("e1", "e2", "page")))),
        ("divider", format!("divider = 0.5\n{}", v2(one("e1", "e2", "page")))),
        ("entries in v2", v2("[[entry]]\nid = \"e1\"\ntitle = \"x\"\nkind = \"page\"\n".into())),
        ("unknown row key", v2(format!("{}colour = 1\n{}", row_toml("e1"), page_toml("row.left", "e2", "page")))),
        ("focus in a row", v2(format!("{}focus = \"right\"\n{}", row_toml("e1"), page_toml("row.left", "e2", "page")))),
        ("unknown page key", v2(format!("{}surprise = 1\n", one("e1", "e2", "page")))),
        ("bad kind", v2(one("e1", "e2", "spaceship"))),
        ("capital kind", v2(one("e1", "e2", "Page"))),
        ("empty kind", v2(one("e1", "e2", ""))),
        ("page id repeated in a row", v2(pair("e1", "e2", "e2"))),
        ("page id repeated across rows", v2(format!("{}{}", one("e1", "e2", "page"), one("e3", "e2", "page")))),
        ("page id repeated across sides", v2(format!("{}{}", pair("e1", "e2", "e4"), one("e3", "e4", "page")))),
        ("row id repeated", v2(format!("{}{}", one("e1", "e2", "page"), one("e1", "e3", "page")))),
        ("right but no left", v2(format!("{}{}", row_toml("e1"), page_toml("row.right", "e2", "page")))),
        ("no pages", v2(row_toml("e1"))),
        ("a third page", v2(format!("{}{}", pair("e1", "e2", "e3"), page_toml("row.middle", "e4", "page")))),
        ("left as a list", v2(format!("{}{}{}", row_toml("e1"), page_toml("[row.left]", "e2", "page"), page_toml("[row.left]", "e3", "page")))),
        ("left as text", v2(format!("{}left = \"e2\"\n", row_toml("e1")))),
        ("rows in v1", format!("version = 1\n{}", one("e1", "e2", "page"))),
        ("v1 bad kind", "version = 1\n[[entry]]\nid = \"e1\"\ntitle = \"x\"\nkind = \"spaceship\"".into()),
        ("v1 unknown key", "version = 1\n[[entry]]\nid = \"e1\"\ntitle = \"x\"\nkind = \"page\"\nsurprise = 1".into()),
        ("v1 repeated id", "version = 1\n[[entry]]\nid = \"e1\"\ntitle = \"a\"\nkind = \"page\"\n[[entry]]\nid = \"e1\"\ntitle = \"b\"\nkind = \"page\"".into()),
        ("v1 bad id", "version = 1\n[[entry]]\nid = \"../x\"\ntitle = \"a\"\nkind = \"page\"".into()),
        ("v1 id of too many digits", edge_v1("e9999999999")),
        // Version 4 (D177): a row of one to three pages, as a list.
        ("v4 no pages", v4(row_toml("e1"))),
        ("v4 four pages", v4(format!("{}{}", row3("e1", "e2", "e3", "e4"), page_toml("[row.page]", "e5", "page")))),
        ("v4 page as one table", v4(format!("{}{}", row_toml("e1"), page_toml("row.page", "e2", "page")))),
        ("v4 left page", v4(format!("{}{}", row_toml("e1"), page_toml("row.left", "e2", "page")))),
        ("v4 right beside pages", v4(format!("{}{}", row3("e1", "e2", "e3", "e4"), page_toml("row.right", "e5", "page")))),
        ("v4 unknown row key", v4(format!("{}colour = 1\n{}", row_toml("e1"), page_toml("[row.page]", "e2", "page")))),
        ("v4 focus in a row", v4(format!("{}focus = 2\n{}", row_toml("e1"), page_toml("[row.page]", "e2", "page")))),
        ("v4 divider", format!("divider = [0.3, 0.6]\n{}", v4(row3("e1", "e2", "e3", "e4")))),
        ("v4 dividers in a row", v4(format!("{}dividers = [0.5]\n{}", row_toml("e1"), page_toml("[row.page]", "e2", "page")))),
        ("v4 selected", format!("version = 4\nselected = \"e1\"\n{}", row3("e1", "e2", "e3", "e4"))),
        ("v4 unknown page key", v4(format!("{}surprise = 1\n", row3("e1", "e2", "e3", "e4")))),
        ("v4 bad kind", v4(format!("{}{}", row_toml("e1"), page_toml("[row.page]", "e2", "spaceship")))),
        ("v4 page id repeated in a row", v4(row3("e1", "e2", "e3", "e2"))),
        ("v4 page id repeated across rows", v4(format!("{}{}", row3("e1", "e2", "e3", "e4"), row3("e5", "e6", "e7", "e4")))),
        ("v4 row id repeated", v4(format!("{}{}", row3("e1", "e2", "e3", "e4"), row3("e1", "e6", "e7", "e8")))),
        ("v4 a page as text", v4(format!("{}page = [\"e2\"]\n", row_toml("e1")))),
        ("v3 pages as a list", format!("version = 3\n{}{}", row_toml("e1"), page_toml("[row.page]", "e2", "page"))),
        ("v2 pages as a list", v2(format!("{}{}", row_toml("e1"), page_toml("[row.page]", "e2", "page")))),
        // Version 5: items and sections.
        ("v5 unknown top key", format!("{}surprise = 1\n", v5(String::new()))),
        ("v5 unknown item key", v5(format!("{}colour = 1\n{}", item_toml("e1"), page_toml("[item.page]", "e2", "page")))),
        ("v5 folder in a row", v5(format!("{}folder = \"A\"\n{}", item_toml("e1"), page_toml("[item.page]", "e2", "page")))),
        ("v5 unknown section key", v5(section("e1", "colour = 1\n"))),
        ("v5 section with no name", v5("[[item]]\nkind = \"section\"\nid = \"e1\"\n".into())),
        ("v5 name as a number", v5("[[item]]\nkind = \"section\"\nid = \"e1\"\nname = 3\n".into())),
        ("v5 collapsed as text", v5(section("e1", "collapsed = \"yes\"\n"))),
        ("v5 unknown key in a section's row", v5(section("e1", &format!("[[item.row]]\nid = \"e2\"\ncolour = 1\n{}", page_toml("[item.row.page]", "e3", "page"))))),
        ("v5 kind in a section's row", v5(section("e1", &format!("[[item.row]]\nkind = \"row\"\nid = \"e2\"\n{}", page_toml("[item.row.page]", "e3", "page"))))),
        ("v5 a section in a section", v5(section("e1", "[[item.row]]\nkind = \"section\"\nid = \"e2\"\nname = \"T\"\n"))),
        ("v5 unknown page key", v5(format!("{}surprise = 1\n", item("e1", "e2")))),
        ("v5 an item of no kind", v5(format!("[[item]]\nid = \"e1\"\n{}", page_toml("[item.page]", "e2", "page")))),
        ("v5 an item of another kind", v5(format!("[[item]]\nkind = \"folder\"\nid = \"e1\"\n{}", page_toml("[item.page]", "e2", "page")))),
        ("v5 no pages", v5(item_toml("e1"))),
        ("v5 no pages in a section's row", v5(section("e1", "[[item.row]]\nid = \"e2\"\npage = []\n"))),
        ("v5 four pages", v5(format!("{}{}{}{}", item("e1", "e2"), page_toml("[item.page]", "e3", "page"), page_toml("[item.page]", "e4", "page"), page_toml("[item.page]", "e5", "page")))),
        ("v5 v4's rows", v5(format!("{}{}", row_toml("e1"), page_toml("[row.page]", "e2", "page")))),
        ("v5 id of too many digits", v5(item("e1", "e9999999999"))),
    ];
    for bad in ["r1", "p1", "../x", "e01", "e0", "e", "", "e1/", "E1", "e1234567890", " e1"] {
        cases.push(("bad row id", v2(one(bad, "e2", "page"))));
        cases.push(("bad left id", v2(one("e1", bad, "page"))));
        cases.push(("bad right id", v2(pair("e1", "e2", bad))));
        cases.push(("v4 bad row id", v4(row3(bad, "e2", "e3", "e4"))));
        cases.push(("v4 bad third page id", v4(row3("e1", "e2", "e3", bad))));
        cases.push(("v5 bad row id", v5(item(bad, "e2"))));
        cases.push(("v5 bad page id", v5(item("e1", bad))));
        cases.push(("v5 bad section id", v5(section(bad, ""))));
        cases.push(("v5 bad id of a section's row", v5(section("e1", &format!("[[item.row]]\nid = \"{bad}\"\n{}", page_toml("[item.row.page]", "e3", "page"))))));
    }
    for (what, text) in cases {
        match Navigator::from_toml(&text) {
            Err(Damaged(why)) => assert!(!why.is_empty(), "{what}: no reason given"),
            Ok(n) => panic!("{what} was read as {:?} from\n{text}", n.items()),
        }
    }
}
```

### Ids made after loading are new

A typed URL with nothing selected (as at launch), then New and a new page
from a page, repeated, moving pages out of their rows and a new section
never give an id the file held, for a page, a row or a section, nor one
given before. This holds for the file sample, whose highest id is a
section's, for a converted version-1 file, for a file whose ids are
sparse and large, and for a version-5 file whose renewed ids are the
highest. This fails if `next` is set from some of the ids only, such as
the pages'.

```rust
#[test]
fn ids_made_after_loading_are_new() {
    let sparse = format!(
        "version = 2\n{}{}{}{}{}",
        row_toml("e40"),
        page_toml("row.left", "e999999", "page"),
        page_toml("row.right", "e7", "page"),
        row_toml("e123456"),
        page_toml("row.left", "e3", "terminal"),
    );
    let renewed = format!("version = 5\n{}{}{}", item_toml("e9"), page_toml("[item.page]", "e9", "page"), page_toml("[item.page]", "e9", "page"));
    for text in [file_sample().to_toml(), VERSION_1.to_string(), sparse, renewed] {
        let mut n = Navigator::from_toml(&text).unwrap();
        let mut seen = all_ids(&n);
        let loaded = seen.clone();
        let fresh = |n: &Navigator, id: String, seen: &mut HashSet<String>| {
            assert!(!loaded.contains(&id), "{id} was in the file");
            assert!(seen.insert(id.clone()), "{id} was given before");
            assert!(valid_id(&id), "{id}");
            assert_ids_unique(n);
        };
        let page = n.typed("https://e.example/");
        fresh(&n, page, &mut seen);
        let r = n.selected().unwrap().to_string();
        fresh(&n, r, &mut seen);
        for _ in 0..10 {
            let id = n.new_launcher();
            fresh(&n, id, &mut seen);
            let r = n.selected().unwrap().to_string();
            fresh(&n, r, &mut seen);
            let focused = n.focused_page().unwrap().id.clone();
            assert!(n.close(&focused));
            let opener = n.focused_page().unwrap().id.clone();
            let page = n.ids().take();
            assert!(n.open_after(&opener, page.clone(), "https://e.example/"));
            fresh(&n, page, &mut seen);
            let r = n.selected().unwrap().to_string();
            fresh(&n, r, &mut seen);
            let s = n.new_section(0, "S");
            fresh(&n, s, &mut seen);
        }
        let shared: Vec<String> = n.rows().iter().filter(|r| r.pages.len() > 1).map(|r| r.pages[1].id.clone()).collect();
        for p in shared {
            let before: HashSet<String> = row_ids(&n).into_iter().collect();
            assert!(n.move_out(&p, 0));
            let made: Vec<String> = row_ids(&n).into_iter().filter(|x| !before.contains(x)).collect();
            assert_eq!(made.len(), 1);
            fresh(&n, made[0].clone(), &mut seen);
        }
    }
}
```

### A file the navigator can't continue from is damaged (B12)

A loaded navigator makes its new ids from the highest id it read, and an id
past nine digits is one `valid_id` refuses, so the file would not read again
and the pane's messages would refuse the id. A file holding such an id, or
one whose next id would be invalid, is damaged, as D31 treats a file that
can't be read (B12).

`edge_file` is a version-2 file with one row: the row, its left page and an
optional right page, with the given ids. The highest id is put in each place
it can be: the row, the left page, the right page.

```rust
fn edge_file(row: &str, left: &str, right: Option<&str>) -> String {
    let mut text = format!("version = 2\n{}{}", row_toml(row), page_toml("row.left", left, "terminal"));
    if let Some(r) = right {
        text.push_str(&page_toml("row.right", r, "page"));
    }
    text
}
```

`edge_v1` is a version-1 file with one entry.

```rust
fn edge_v1(id: &str) -> String {
    format!("version = 1\n[[entry]]\nid = \"{id}\"\ntitle = \"Terminal\"\nkind = \"terminal\"\n")
}
```

The positive control: files whose highest id is `e999999995` load, in every
place, and a new row made from them has a page and a row id `valid_id`
accepts, and is saved to a file that reads again. So the tests below can't
pass by every edge file being refused. The control sits two rows below the
edge: its new row takes `e999999996` and `e999999997`, so the saved file
still has room for one more row, and must read again. This fails if
`continues` refuses too early.

```rust
#[test]
fn a_file_just_below_the_last_ids_loads_and_continues() {
    for text in [
        edge_file("e999999995", "e1", None),
        edge_file("e1", "e999999995", None),
        edge_file("e1", "e2", Some("e999999995")),
    ] {
        let mut n = Navigator::from_toml(&text).unwrap_or_else(|d| panic!("control: {d:?}\n{text}"));
        let page = n.new_launcher();
        let row = n.selected().unwrap().to_string();
        assert!(valid_id(&page) && valid_id(&row), "control: new ids {page:?}, {row:?} from\n{text}");
        assert!(Navigator::from_toml(&n.to_toml()).is_ok(), "control: the saved file reads again");
    }
}
```

The claim itself: a file whose next row's two ids would not both be valid
is damaged, wherever its highest id is, in versions 2, 1 and 5, and also
when it is the ids given on reading that take the last ones: a folder's
new section, or a version-5 repeated id renewed. That is a file holding
`e999999999` (the next id is `e1000000000`) or `e999999998` (the next
row's own id would be `e1000000000`). This fails if `continues` checks
only the next id rather than the next two, or isn't applied to one of the
versions, or is applied before the ids given on reading.

```rust
#[test]
fn a_file_whose_next_id_would_be_invalid_is_damaged() {
    let cases = [
        ("row id", edge_file("e999999999", "e1", None)),
        ("left page id", edge_file("e1", "e999999999", None)),
        ("right page id", edge_file("e1", "e2", Some("e999999999"))),
        ("version-1 entry id", edge_v1("e999999999")),
        ("row id e999999998", edge_file("e999999998", "e1", None)),
        ("left page id e999999998", edge_file("e1", "e999999998", None)),
        ("right page id e999999998", edge_file("e1", "e2", Some("e999999998"))),
        ("version-1 entry id e999999998", edge_v1("e999999998")),
        ("a folder's section takes e999999998", edge_file("e1", "e999999997", None).replace("folder = \"\"", "folder = \"A\"")),
        ("version-5 page id", format!("version = 5\n{}{}", item_toml("e1"), page_toml("[item.page]", "e999999999", "page"))),
        ("version-5 renewed id takes e999999998", format!("version = 5\n{}{}{}", item_toml("e1"), page_toml("[item.page]", "e999999997", "page"), page_toml("[item.page]", "e1", "page"))),
    ];
    for (what, text) in cases {
        match Navigator::from_toml(&text) {
            Err(Damaged(why)) => assert!(!why.is_empty(), "{what}: no reason given"),
            Ok(n) => panic!("{what}: a file at the last ids was read as {:?}", n.items()),
        }
    }
}
```

`edge_files` are the edge files the test below tries: small ids to past
nine digits, in each place, and in version 1.

```rust
fn edge_files() -> Vec<String> {
    let mut files = Vec::new();
    for id in ["e1", "e9", "e99999999", "e999999997", "e999999998", "e999999999", "e1000000000"] {
        let other = if id == "e1" { "e2" } else { "e1" };
        files.push(edge_file(id, other, None));
        files.push(edge_file("e1", "e2", Some(if id == "e1" { "e3" } else { id })));
        files.push(edge_v1(id));
    }
    files
}
```

From any file that loads, the first new row's two ids are valid and the
navigator saves. The saved file must also read again, except at the edge:
a row made from a file whose highest id is `e999999997` takes the last two
ids, and the file then holding `e999999999` is damaged. That is an
accepted, named limit, not a guarantee: a file the browser saves itself
reaches it only after about a billion new rows, so "every file the browser
saves reads again" holds in practice but not at the very last ids. The
edge is skipped by name here, so every other saved file is still checked.
This fails if a navigator loaded from a good file saves one that doesn't
read again.

```rust
#[test]
fn every_file_that_loads_can_save_its_first_new_row() {
    let mut reread = 0;
    for text in edge_files() {
        let Ok(mut n) = Navigator::from_toml(&text) else { continue };
        let page = n.new_launcher();
        let row = n.selected().unwrap().to_string();
        assert!(valid_id(&page) && valid_id(&row), "new row {row:?} with page {page:?} from\n{text}");
        let saved = n.to_toml();
        assert!(saved.starts_with("version = 7"), "the navigator saves:\n{saved}");
        // The accepted limit: a row that takes the last valid id leaves a
        // file with no room for another row.
        if row == "e999999999" || page == "e999999999" {
            continue;
        }
        assert!(Navigator::from_toml(&saved).is_ok(), "the saved file is damaged:\n{saved}");
        reread += 1;
    }
    assert!(reread >= 6, "control: only {reread} saved files were read again");
}
```

### The file changes exactly when what it holds does

Main writes the file only when `to_toml` gives text other than what the
file holds, so the text must change exactly when what it holds does: the
items, the pane or the frame, not the selection, the focus or a split
(`where_the_user_is_never_changes_the_file`). Every refused operation
leaves the text as it was, and so do a select of the row already selected
and a click on the page already focused. This fails if a refused
operation changes something, or the text depends on anything else.

```rust
#[test]
fn refused_operations_and_repeats_change_nothing_written() {
    let mut n = Navigator::from_toml(VERSION_2).unwrap();
    for r in ["e1", "e3"] {
        n.select(r);
        n.click(1);
        let text = n.to_toml();
        n.select(r);
        n.click(1);
        n.click(2);
        assert_eq!(n.to_toml(), text, "with {r} selected, the same selection again");
        assert!(!n.move_out("e9", 0), "an unknown page");
        assert!(!n.close("e9") && !n.move_row("e9", 0) && !n.move_page("e9", "e1", 0));
        assert!(!n.move_row_to("e1", Some("e9"), 0) && !n.rename_section("e9", "x") && !n.set_collapsed("e9", true));
        assert!(!n.set_split(vec![0.5, 0.6]), "a split of the wrong length");
        assert_eq!(n.to_toml(), text, "with {r} selected");
    }
}
```

Every change that succeeds changes the text: New, a typed URL over a
page, over a terminal and with nothing selected, a move to another place,
a page joining a row at its start, at its end, and across sections, a
reorder of a pair and of a row of three, a page moved out of a pair and
out of a row of three, closing a single row's page, one page of a pair,
and one of a row of three; and making, naming, collapsing, moving and
deleting a section, and moving a row into one. Each starts from the file
sample, read from its file. This fails if a change isn't written, so main
would never save it.

```rust
#[test]
fn every_change_to_what_the_file_holds_changes_what_is_written() {
    let fresh = || Navigator::from_toml(&file_sample().to_toml()).unwrap();
    let text = fresh().to_toml();
    type Change = fn(&mut Navigator) -> bool;
    let cases: [(&str, Change); 22] = [
        ("new", |n| !n.new_launcher().is_empty()),
        ("typed, nothing selected", |n| !n.typed("https://t.example/").is_empty()),
        ("typed over a page", |n| n.select("e6") && !n.typed("https://t.example/").is_empty()),
        ("typed over a terminal", |n| n.select("e1") && !n.typed("https://t.example/").is_empty()),
        ("move", |n| n.move_row("e1", 1)),
        ("join at the start", |n| n.move_page("e4", "e6", 0)),
        ("join at the end", |n| n.move_page("e5", "e6", 1)),
        ("join across sections", |n| n.move_page("e9", "e1", 1)),
        ("reorder a pair", |n| n.move_page("e4", "e3", 1)),
        ("reorder a row of three", |n| n.move_page("e17", "e20", 2)),
        ("out of a pair", |n| n.move_out("e5", 3)),
        ("out of a row of three", |n| n.move_out("e18", 5)),
        ("close a single row", |n| n.close("e2")),
        ("close half a pair", |n| n.close("e5")),
        ("close one of three", |n| n.close("e18")),
        ("new section", |n| !n.new_section(0, "New").is_empty()),
        ("rename", |n| n.rename_section("e30", "Elsewhere")),
        ("collapse", |n| n.set_collapsed("e30", true)),
        ("move a section", |n| n.move_section("e30", 0)),
        ("delete a section", |n| n.delete_section("e30")),
        ("a row into a section", |n| n.move_row_to("e1", Some("e30"), 0)),
        ("a page out into a section", |n| n.move_out_to("e7", Some("e30"), 0)),
    ];
    for (what, op) in cases {
        let mut n = fresh();
        let before = held(&n);
        assert!(op(&mut n), "{what} was refused");
        assert_ne!(held(&n), before, "{what} changed nothing held");
        assert_ne!(n.to_toml(), text, "{what} changed what is held but not the text");
    }
}
```

Over a fixed-seed sequence of random operations, the text changes after an
operation exactly when what it holds does. A move to the place a row
already has, or a URL typed over a page that already has it and no title,
succeeds and changes nothing, so it changes no text either. The sequence
is checked to reach both outcomes often. This fails on any operation
whose effect on what is held and on the text disagree.

```rust
#[test]
fn the_text_changes_exactly_when_what_it_holds_does() {
    let mut rng = Lcg(0x5a7e_0b1e);
    let mut n = file_sample();
    let mut changed = 0;
    for step in 1..=3000 {
        let (was, text) = (held(&n), n.to_toml());
        random_op(&mut n, &mut rng);
        let held_changed = held(&n) != was;
        assert_eq!(n.to_toml() != text, held_changed, "step {step}: what is held changed {held_changed}");
        changed += usize::from(held_changed);
    }
    // The sequence exercises both outcomes.
    assert!(changed > 300 && changed < 2700, "{changed}");
}
```

### Reading and saving the file

`folder` makes an empty folder of its own for a test, under the system's
temporary folder; `nav_text` reads the navigator file in a folder.

```rust
fn folder(tag: &str) -> std::path::PathBuf {
    let dir = std::env::temp_dir().join(format!("mako-navigator-file-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}
```

```rust
fn nav_text(dir: &std::path::Path) -> std::io::Result<String> {
    std::fs::read_to_string(dir.join("navigator.toml"))
}
```

No file is an empty navigator, with nothing set aside, and the first save
writes it; saving the same rows again writes nothing. A file that reads is
the navigator it holds, and saving those rows writes nothing either. This
fails if a missing file is taken as damaged, a save reports a write it
didn't make, or unchanged rows are written.

```rust
#[test]
fn the_file_is_written_only_when_the_rows_change() {
    let dir = folder("none");
    let (mut file, rows, _, _, aside) = NavigatorFile::read(&dir);
    assert!(aside.is_none() && rows.rows().is_empty());
    let n = file_sample();
    assert!(matches!(file.save(&n, &Marks::new(), &Modes::new()), Saved::Written));
    assert_eq!(nav_text(&dir).unwrap(), n.to_toml());
    assert!(matches!(file.save(&n, &Marks::new(), &Modes::new()), Saved::Unchanged));

    let (mut file, rows, _, _, aside) = NavigatorFile::read(&dir);
    assert!(aside.is_none());
    assert_eq!(rows.rows(), n.rows());
    assert!(matches!(file.save(&rows, &Marks::new(), &Modes::new()), Saved::Unchanged));
    std::fs::remove_dir_all(&dir).unwrap();
}
```

A file holding a mark gives it back as it is read, and saving the rows
with those marks writes nothing; saving them once the mark has gone
(the page named by the user, say) writes the file without it. This
fails if the read loses the marks, or a save leaves a mark main no
longer holds.

```rust
#[test]
fn the_file_gives_its_marks_and_writes_the_ones_held() {
    let dir = folder("marks");
    std::fs::write(dir.join("navigator.toml"), VERSION_7).unwrap();
    let (mut file, rows, read, _, aside) = NavigatorFile::read(&dir);
    assert!(aside.is_none());
    assert_eq!(read, marks(&[("e7", "file:///home/me/notes/plan.md", LinkFrom::Markdown)]));
    assert!(matches!(file.save(&rows, &read, &Modes::new()), Saved::Unchanged), "as the file holds it");
    assert!(matches!(file.save(&rows, &Marks::new(), &Modes::new()), Saved::Written));
    assert!(!nav_text(&dir).unwrap().contains("link"), "the mark gone");
    std::fs::remove_dir_all(&dir).unwrap();
}
```

A file that can't be read (here a folder in its place) is set aside, not
lost: it is renamed with a timestamp, the navigator starts empty, the
notice names where it was kept, and saving goes on. This fails if a read
error other than a missing file is taken as no file.

```rust
#[test]
fn an_unreadable_file_is_set_aside() {
    let dir = folder("unreadable");
    std::fs::create_dir(dir.join("navigator.toml")).unwrap();
    let (mut file, rows, _, _, aside) = NavigatorFile::read(&dir);
    let aside = aside.expect("set aside");
    assert!(rows.rows().is_empty() && aside.saving);
    assert!(aside.kept.is_dir() && !dir.join("navigator.toml").exists());
    assert!(aside.notice.contains(aside.kept.file_name().unwrap().to_str().unwrap()), "{}", aside.notice);
    assert!(matches!(file.save(&file_sample(), &Marks::new(), &Modes::new()), Saved::Written));
    std::fs::remove_dir_all(&dir).unwrap();
}
```

A damaged file of rows of three (D177) is handled as any damaged file is
(D31): a version-4 row of four pages is set aside whole, under the
timestamped name the notice gives, with its text as it was; the navigator
starts empty, saving goes on, and the first save writes version 7. A
version-3 file on disk is not damaged: it reads, and is written as version
6 at the next save that has something to write, and not before. This fails
if a damaged version-4 file is read in part or lost, or if a version-3
file is set aside or rewritten before the rows change.

```rust
#[test]
fn a_damaged_rows_file_is_set_aside_and_an_old_one_converted() {
    let dir = folder("damaged-v4");
    let page = |id: &str| page_toml("[row.page]", id, "page");
    let four = format!("version = 4\n{}{}{}{}{}", row_toml("e1"), page("e2"), page("e3"), page("e4"), page("e5"));
    std::fs::write(dir.join("navigator.toml"), &four).unwrap();
    let (mut file, rows, _, _, aside) = NavigatorFile::read(&dir);
    let aside = aside.expect("set aside");
    assert!(rows.rows().is_empty() && aside.saving);
    assert_eq!(std::fs::read_to_string(&aside.kept).unwrap(), four, "kept whole");
    assert!(aside.notice.contains(aside.kept.file_name().unwrap().to_str().unwrap()), "{}", aside.notice);
    assert!(matches!(file.save(&file_sample(), &Marks::new(), &Modes::new()), Saved::Written));
    assert!(nav_text(&dir).unwrap().starts_with("version = 7\n"));
    std::fs::remove_dir_all(&dir).unwrap();

    let dir = folder("v3");
    std::fs::write(dir.join("navigator.toml"), VERSION_3).unwrap();
    let (mut file, mut rows, _, _, aside) = NavigatorFile::read(&dir);
    assert!(aside.is_none(), "a version-3 file is not damaged");
    assert_eq!(rows.rows().len(), 2);
    assert_eq!(nav_text(&dir).unwrap(), VERSION_3, "read, not rewritten");
    assert!(matches!(file.save(&rows, &Marks::new(), &Modes::new()), Saved::Unchanged), "nothing to write yet");
    assert!(rows.move_page("e3", "e1", 0));
    assert!(matches!(file.save(&rows, &Marks::new(), &Modes::new()), Saved::Written));
    let text = nav_text(&dir).unwrap();
    assert!(text.starts_with("version = 7\n"), "{text}");
    assert_eq!(Navigator::from_toml(&text).unwrap().items(), rows.items());
    std::fs::remove_dir_all(&dir).unwrap();
}
```

A file that can't be read and can't be moved aside turns saving off, so it
is never written over. Here the data folder is a file, so the navigator's
file in it can be neither read nor renamed; then the file is replaced by a
folder, where a save could be written, and none is. This fails if saving
stays on.

```rust
#[test]
fn a_file_that_cannot_be_moved_aside_turns_saving_off() {
    let base = folder("unmovable");
    let dir = base.join("data");
    std::fs::write(&dir, "").unwrap();
    let (mut file, _, _, _, aside) = NavigatorFile::read(&dir);
    let aside = aside.expect("set aside");
    assert!(!aside.saving && aside.notice.contains("moved aside"), "{}", aside.notice);
    std::fs::remove_file(&dir).unwrap();
    std::fs::create_dir(&dir).unwrap();
    assert!(matches!(file.save(&file_sample(), &Marks::new(), &Modes::new()), Saved::Unchanged));
    assert!(nav_text(&dir).is_err(), "nothing written");
    std::fs::remove_dir_all(&base).unwrap();
}
```

A save that fails (B25) reports the failure, with a notice the first time
only, and keeps the change unsaved, so the next save tries again and writes
it. The write fails because a file stands where the data folder would be
made. This fails if a failed write is reported as written, the notice is
given every time or never, or a failure is taken as saved.

```rust
#[test]
fn a_failed_save_is_reported_once_and_tried_again() {
    let base = folder("failing");
    let dir = base.join("data");
    let (mut file, _, _, _, aside) = NavigatorFile::read(&dir);
    assert!(aside.is_none());
    std::fs::write(&dir, "").unwrap();
    let n = file_sample();
    assert!(matches!(file.save(&n, &Marks::new(), &Modes::new()), Saved::Failed { notice: Some(_), .. }), "the first failure");
    assert!(matches!(file.save(&n, &Marks::new(), &Modes::new()), Saved::Failed { notice: None, .. }), "reported once");
    std::fs::remove_file(&dir).unwrap();
    assert!(matches!(file.save(&n, &Marks::new(), &Modes::new()), Saved::Written));
    assert_eq!(nav_text(&dir).unwrap(), n.to_toml());
    std::fs::remove_dir_all(&base).unwrap();
}
```

## The history

These tests check the history of trusted visits (D168): `history.toml` in
the data folder, one `[[visit]]` table appended per visit, recorded only
while trusted, never rewritten (`ui.md`, "The history"). They are written
before the code (M5 part 2, T6), against this shape:

- `History::open(dir)` reads the file once, at launch, only to check it:
  it gives the history and, for a damaged file, what was set aside
  (`SetAside`, as the navigator's file gives; `saving` says whether visits
  are still recorded).
- A visit is a committed top-level load of a web page's view. Main tells
  the history of each commit, `commit(page, url, trusted, at)`, with the
  page's id, the address, the trust switch and the time in Unix seconds; of
  each title the page reports, `title(page, title)`; and of the end of the
  page's view, `end(page)`. Each answers what it appended
  (`Appended`).
- A trusted commit's visit waits for its title: it is appended at the
  first of its page's first title that isn't empty (with that title), the
  view ending (`end`), the page's next commit, and
  the history being dropped (the browser's end), each without a title.
- Only `http`, `https` and `file` addresses are recorded.
- The time is written as a TOML offset date-time, which is RFC 3339, in
  UTC (`rfc3339`).
- A new file starts with `version = 1`.
- `clear` removes the file (D180's Clear Browsing Data…, T9's menu), and
  any visit still waiting.

`hist_text` reads the history file in a folder, and `visits` parses it as
TOML and gives its visits as tables.

```rust
fn hist_text(dir: &std::path::Path) -> std::io::Result<String> {
    std::fs::read_to_string(dir.join("history.toml"))
}

fn visits(text: &str) -> Vec<toml::Table> {
    let doc: toml::Table = toml::from_str(text).unwrap_or_else(|e| panic!("valid TOML: {e}\n{text}"));
    doc.get("visit")
        .map(|v| v.as_array().expect("visit is an array").iter().map(|t| t.as_table().expect("a table").clone()).collect())
        .unwrap_or_default()
}
```

### The time

`rfc3339` writes Unix seconds as an RFC 3339 date-time in UTC, to the
second, with `Z`: the epoch, a leap day, the last second of a century and
the first day after a century that is no leap year. This fails if the
calendar is off by a day anywhere, or the zone isn't UTC.

```rust
#[test]
fn the_time_is_rfc_3339_in_utc() {
    assert_eq!(rfc3339(0), "1970-01-01T00:00:00Z");
    assert_eq!(rfc3339(951_868_799), "2000-02-29T23:59:59Z");
    assert_eq!(rfc3339(946_684_799), "1999-12-31T23:59:59Z");
    assert_eq!(rfc3339(4_107_542_400), "2100-03-01T00:00:00Z");
    assert_eq!(rfc3339(1_795_428_930), "2026-11-23T10:15:30Z");
}
```

### A visit is appended

A trusted commit and then its title append one `[[visit]]` table: the
file parses back as TOML, with `version = 1`, and the visit holds the
address, the title and the time, the time a TOML date-time (not a
string) that is the commit's. The answer names what was written. This
fails if nothing is written, the file isn't valid TOML, or a field is
missing or of the wrong kind.

```rust
#[test]
fn a_trusted_visit_is_appended_with_its_title_and_time() {
    let dir = folder("history-one");
    let (mut history, aside) = History::open(&dir);
    assert!(aside.is_none());
    assert!(matches!(history.commit("e1", "https://example.com/a", true, 1_795_428_930), Appended::Nothing));
    assert!(hist_text(&dir).is_err(), "nothing yet: the visit waits for its title");
    match history.title("e1", "Page A") {
        Appended::Written(v) => assert_eq!(v, Visit { url: "https://example.com/a".into(), title: Some("Page A".into()), at: 1_795_428_930 }),
        _ => panic!("the visit is written once its title is known"),
    }
    let text = hist_text(&dir).unwrap();
    let doc: toml::Table = toml::from_str(&text).unwrap();
    assert_eq!(doc.get("version").and_then(|v| v.as_integer()), Some(1), "{text}");
    let v = visits(&text);
    assert_eq!(v.len(), 1, "{text}");
    assert_eq!(v[0].get("url").and_then(|u| u.as_str()), Some("https://example.com/a"));
    assert_eq!(v[0].get("title").and_then(|t| t.as_str()), Some("Page A"));
    let time = v[0].get("time").and_then(|t| t.as_datetime()).unwrap_or_else(|| panic!("a date-time: {text}"));
    assert_eq!(time.to_string(), "2026-11-23T10:15:30Z");
    std::fs::remove_dir_all(&dir).unwrap();
}
```

The file is only ever appended to: after each further visit, the text
before it is the start of the text after, byte for byte, and the visits
are in the order they were made. A history opened again on the same
folder (a relaunch) appends after what the file held. A title with
quotes, a backslash and a line break, and an address with a quote, are
written as TOML strings and read back as they were. This fails if the
file is rewritten, a visit is lost, or a string isn't escaped.

```rust
#[test]
fn the_file_is_only_appended() {
    let dir = folder("history-append");
    let (mut history, _) = History::open(&dir);
    let odd = "say \"hi\" \\ there\nnext";
    let pages = [("https://a.test/", "A"), ("https://b.test/q=\"x\"", odd), ("http://c.test/", "C")];
    let mut before = String::new();
    for (i, (url, title)) in pages.iter().enumerate() {
        history.commit("e1", url, true, 1_000 + i as u64);
        assert!(matches!(history.title("e1", title), Appended::Written(_)));
        let now = hist_text(&dir).unwrap();
        assert!(now.starts_with(&before) && now.len() > before.len(), "appended:\n{before}\n---\n{now}");
        before = now;
    }
    drop(history);
    let (mut history, aside) = History::open(&dir);
    assert!(aside.is_none(), "a file of ours is not damaged");
    history.commit("e9", "https://d.test/", true, 2_000);
    history.end("e9");
    let now = hist_text(&dir).unwrap();
    assert!(now.starts_with(&before), "a relaunch appends");
    let v = visits(&now);
    let got: Vec<(&str, Option<&str>)> =
        v.iter().map(|t| (t["url"].as_str().unwrap(), t.get("title").and_then(|x| x.as_str()))).collect();
    assert_eq!(got, vec![("https://a.test/", Some("A")), ("https://b.test/q=\"x\"", Some(odd)), ("http://c.test/", Some("C")),
                         ("https://d.test/", None)]);
    assert_eq!(now.matches("version").count(), 1, "one version line, at the start:\n{now}");
    std::fs::remove_dir_all(&dir).unwrap();
}
```

### Untrusted visits are never written

An untrusted commit is never written, whatever follows it: its title, the
end of its view, the next commit, the history's end. No file is made. A
trusted visit after it is the only one written. This fails if any
untrusted visit reaches the file.

```rust
#[test]
fn untrusted_visits_are_never_written() {
    let dir = folder("history-untrusted");
    {
        let (mut history, _) = History::open(&dir);
        assert!(matches!(history.commit("e1", "https://secret.test/1", false, 1), Appended::Nothing));
        assert!(matches!(history.title("e1", "Secret"), Appended::Nothing));
        assert!(matches!(history.end("e1"), Appended::Nothing));
        history.commit("e1", "https://secret.test/2", false, 2);
        history.commit("e3", "https://secret.test/3", false, 3);
        assert!(matches!(history.commit("e1", "https://secret.test/4", false, 4), Appended::Nothing));
        assert!(hist_text(&dir).is_err(), "no file is made for untrusted visits");
        history.commit("e5", "https://kept.test/", true, 5);
        history.end("e5");
        history.commit("e3", "https://secret.test/5", false, 6);
    }
    let text = hist_text(&dir).unwrap();
    assert!(!text.contains("secret"), "{text}");
    assert_eq!(visits(&text).len(), 1, "{text}");
    std::fs::remove_dir_all(&dir).unwrap();
}
```

### When a visit is written

A visit is written once: at its first title that isn't empty; a later
title doesn't write it again. Without a title it is written, with no
`title` key, at the first of the end of its view (`end`), the
page's next commit, and the history's end; `end` with nothing waiting
writes nothing. Visits of two pages wait apart. This fails if a visit is
written twice, lost, or given another page's title.

```rust
#[test]
fn each_visit_is_written_once_at_its_title_or_its_end() {
    let dir = folder("history-when");
    {
        let (mut history, _) = History::open(&dir);
        history.commit("e1", "https://a.test/", true, 1);
        assert!(matches!(history.title("e1", ""), Appended::Nothing), "an empty title waits");
        assert!(matches!(history.title("e1", "A"), Appended::Written(_)));
        assert!(matches!(history.title("e1", "A again"), Appended::Nothing), "written once");
        assert!(matches!(history.end("e1"), Appended::Nothing), "nothing waits");

        history.commit("e1", "https://b.test/", true, 2);
        history.commit("e3", "https://c.test/", true, 3);
        match history.commit("e1", "https://d.test/", true, 4) {
            Appended::Written(v) => assert_eq!((v.url.as_str(), v.title), ("https://b.test/", None)),
            _ => panic!("the next commit writes the visit before it"),
        }
        assert!(matches!(history.title("e3", "C"), Appended::Written(_)), "e3's visit waits apart from e1's");
        match history.end("e1") {
            Appended::Written(v) => assert_eq!(v.url, "https://d.test/"),
            _ => panic!("the view's end writes it"),
        }
        history.commit("e5", "https://e.test/", true, 5);
    }
    let text = hist_text(&dir).unwrap();
    let v = visits(&text);
    let got: Vec<(&str, Option<&str>)> =
        v.iter().map(|t| (t["url"].as_str().unwrap(), t.get("title").and_then(|x| x.as_str()))).collect();
    assert_eq!(got, vec![("https://a.test/", Some("A")), ("https://b.test/", None), ("https://c.test/", Some("C")),
                         ("https://d.test/", None), ("https://e.test/", None)], "{text}");
    std::fs::remove_dir_all(&dir).unwrap();
}
```

### What a page gives is bounded first

Titles and addresses come from pages, so the history keeps them as the
rows do (`MAX_TITLE_CHARS`, `MAX_URL`): a title of megabytes is written
trimmed and cut to 200 characters, one that is only spaces is no title
(the visit still waits for one), and an address over 8 KiB isn't
recorded. This fails if a page can make the file grow by more than the
bounds per visit.

```rust
#[test]
fn a_huge_title_or_address_is_bounded_before_it_is_written() {
    let dir = folder("history-bounds");
    {
        let (mut history, _) = History::open(&dir);
        history.commit("e1", "https://a.test/", true, 1);
        assert!(matches!(history.title("e1", "   \n\t "), Appended::Nothing), "only spaces is no title");
        let huge = format!("  {}  ", "é".repeat(4 * 1024 * 1024));
        match history.title("e1", &huge) {
            Appended::Written(v) => assert_eq!(v.title, Some("é".repeat(MAX_TITLE_CHARS))),
            _ => panic!("the first real title writes the visit"),
        }
        let long = format!("https://b.test/{}", "a".repeat(MAX_URL));
        assert!(matches!(history.commit("e3", &long, true, 2), Appended::Nothing));
        assert!(matches!(history.end("e3"), Appended::Nothing), "an address over the bound isn't recorded");
    }
    let text = hist_text(&dir).unwrap();
    assert!(text.len() < 1024, "{} bytes", text.len());
    assert_eq!(visits(&text).len(), 1, "{text}");
    std::fs::remove_dir_all(&dir).unwrap();
}
```

### Which addresses are recorded

Web pages' addresses are recorded: `http`, `https` and `file`. A page
with no address, `about:blank`, and a `data:` address are not, even while
trusted. This fails if a blank or `data:` page is written, or a web page
isn't.

```rust
#[test]
fn only_web_addresses_are_recorded() {
    let dir = folder("history-schemes");
    {
        let (mut history, _) = History::open(&dir);
        for (i, url) in ["", "about:blank", "data:text/html,hello", "https://a.test/", "http://b.test/", "file:///tmp/c.html"]
            .iter()
            .enumerate()
        {
            history.commit(&format!("e{i}"), url, true, i as u64);
            history.end(&format!("e{i}"));
        }
    }
    let text = hist_text(&dir).unwrap();
    let urls: Vec<String> = visits(&text).iter().map(|t| t["url"].as_str().unwrap().to_string()).collect();
    assert_eq!(urls, ["https://a.test/", "http://b.test/", "file:///tmp/c.html"], "{text}");
    std::fs::remove_dir_all(&dir).unwrap();
}
```

### Clearing

`clear` removes the file and drops a visit that is waiting, so nothing of
before reaches the file again; the next visit starts a new file, with
`version = 1`. Clearing with no file succeeds. This fails if the file
survives the clear, or a waiting visit is written after it.

```rust
#[test]
fn clearing_removes_the_file_and_what_waits() {
    let dir = folder("history-clear");
    let (mut history, _) = History::open(&dir);
    history.commit("e1", "https://old.test/", true, 1);
    history.end("e1");
    history.commit("e3", "https://waiting.test/", true, 2);
    history.clear().unwrap();
    assert!(hist_text(&dir).is_err(), "the file is gone");
    assert!(matches!(history.end("e3"), Appended::Nothing), "the waiting visit went with it");
    history.clear().unwrap();
    history.commit("e1", "https://new.test/", true, 3);
    history.end("e1");
    drop(history);
    let text = hist_text(&dir).unwrap();
    assert!(text.starts_with("version = 1\n"), "{text}");
    let urls: Vec<String> = visits(&text).iter().map(|t| t["url"].as_str().unwrap().to_string()).collect();
    assert_eq!(urls, ["https://new.test/"]);
    std::fs::remove_dir_all(&dir).unwrap();
}
```

Clearing also removes every damaged history set aside, this run's and
earlier runs' (`history.toml.damaged-*`): they hold old visits (T6
review, round 2). Nothing else in the folder is touched: the navigator's
damaged files, and a file whose name only starts like one. It does so
with recording off too, once the file is gone. This fails if a set-aside
history survives a clear, or another file goes with it.

```rust
#[test]
fn clearing_removes_the_damaged_histories_set_aside() {
    let dir = folder("history-clear-damaged");
    std::fs::write(dir.join("history.toml.damaged-1"), "old visits").unwrap();
    std::fs::write(dir.join("history.toml"), "not toml [[").unwrap();
    std::fs::write(dir.join("navigator.toml.damaged-2"), "rows").unwrap();
    std::fs::write(dir.join("history.toml.bak"), "mine").unwrap();
    let (mut history, aside) = History::open(&dir);
    assert!(aside.is_some_and(|a| a.saving));
    history.clear().unwrap();
    let mut left: Vec<String> =
        std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().file_name().to_string_lossy().into_owned()).collect();
    left.sort();
    assert_eq!(left, ["history.toml.bak", "navigator.toml.damaged-2"]);
    std::fs::remove_dir_all(&dir).unwrap();
}
```

With recording off (a damaged file that couldn't be moved aside),
clearing turns it on again once the file is gone: here the data folder
is a file, so the history can't be read or moved aside; then it is
replaced by a folder, and after the clear a visit is written. This fails
if a clear leaves recording off.

```rust
#[test]
fn clearing_turns_recording_back_on() {
    let base = folder("history-clear-recording");
    let dir = base.join("data");
    std::fs::write(&dir, "").unwrap();
    let (mut history, aside) = History::open(&dir);
    assert!(aside.is_some_and(|a| !a.saving), "recording off");
    std::fs::remove_file(&dir).unwrap();
    std::fs::create_dir(&dir).unwrap();
    history.clear().unwrap();
    history.commit("e1", "https://a.test/", true, 1);
    assert!(matches!(history.end("e1"), Appended::Written(_)), "recording is on again");
    assert_eq!(visits(&hist_text(&dir).unwrap()).len(), 1);
    std::fs::remove_dir_all(&base).unwrap();
}
```

### A damaged history

A damaged file is set aside as the navigator's is (D31, D44): renamed with
a timestamp, kept whole, a notice naming where; visits are still
recorded, into a new file. Damaged is: not TOML, an unknown version, a
key that isn't `version` or `visit`, a visit with no address or with a
time that isn't a date-time, or with a key of its own we don't write.
This fails if a damaged file is appended to, lost, or taken as sound.

```rust
#[test]
fn a_damaged_history_is_set_aside_and_a_new_one_started() {
    let damaged = [
        "not toml [[",
        "version = 2\n",
        "version = 1\nother = 3\n",
        "version = 1\n[[visit]]\ntime = 2026-11-23T10:15:30Z\n",
        "version = 1\n[[visit]]\nurl = \"https://a.test/\"\ntime = \"yesterday\"\n",
        "version = 1\n[[visit]]\nurl = \"https://a.test/\"\ntime = 2026-11-23T10:15:30Z\ncolour = \"red\"\n",
        "version = 1\n[[visit]]\nurl = \"https://a.test/\"\ntime = 2026-11-23T10:15:30Z\n[[visit]]\nurl = \"https://b.test/\"\ntime = 2026-11-23T10:1",
    ];
    for (i, text) in damaged.iter().enumerate() {
        let dir = folder(&format!("history-damaged-{i}"));
        std::fs::write(dir.join("history.toml"), text).unwrap();
        let (mut history, aside) = History::open(&dir);
        let aside = aside.unwrap_or_else(|| panic!("damaged: {text:?}"));
        assert!(aside.saving, "visits are still recorded");
        assert_eq!(std::fs::read_to_string(&aside.kept).unwrap(), *text, "kept whole");
        let kept = aside.kept.file_name().unwrap().to_str().unwrap().to_string();
        assert!(kept.starts_with("history.toml.damaged-"), "{kept}");
        assert!(aside.notice.contains(&kept), "{}", aside.notice);
        assert!(hist_text(&dir).is_err(), "moved aside");
        history.commit("e1", "https://new.test/", true, 1);
        history.end("e1");
        let now = hist_text(&dir).unwrap();
        assert!(now.starts_with("version = 1\n") && visits(&now).len() == 1, "{now}");
        std::fs::remove_dir_all(&dir).unwrap();
    }
    for sound in ["", "version = 1\n", "version = 1\n[[visit]]\nurl = \"https://a.test/\"\ntime = 2026-11-23T10:15:30Z\n"] {
        let dir = folder("history-sound");
        std::fs::write(dir.join("history.toml"), sound).unwrap();
        let (_, aside) = History::open(&dir);
        assert!(aside.is_none(), "sound: {sound:?}");
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
```

A file that can't be read and can't be moved aside turns recording off,
so it is never appended to: here the data folder is a file, as in the
navigator's test, then replaced by a folder where a visit could be
written, and none is. This fails if visits are still recorded.

```rust
#[test]
fn a_history_that_cannot_be_moved_aside_turns_recording_off() {
    let base = folder("history-unmovable");
    let dir = base.join("data");
    std::fs::write(&dir, "").unwrap();
    let (mut history, aside) = History::open(&dir);
    let aside = aside.expect("set aside");
    assert!(!aside.saving && aside.notice.contains("moved aside"), "{}", aside.notice);
    std::fs::remove_file(&dir).unwrap();
    std::fs::create_dir(&dir).unwrap();
    history.commit("e1", "https://a.test/", true, 1);
    assert!(matches!(history.end("e1"), Appended::Nothing));
    assert!(hist_text(&dir).is_err(), "nothing written");
    std::fs::remove_dir_all(&base).unwrap();
}
```

An append that fails reports it, with a notice the first time only, and
the history goes on: once the folder can be written again, the next visit
is. The write fails because a file stands where the data folder would be.
This fails if a failed append is reported as written, or the notice is
given every time or never.

```rust
#[test]
fn a_failed_append_is_reported_once() {
    let base = folder("history-failing");
    let dir = base.join("data");
    let (mut history, aside) = History::open(&dir);
    assert!(aside.is_none());
    std::fs::write(&dir, "").unwrap();
    history.commit("e1", "https://a.test/", true, 1);
    assert!(matches!(history.end("e1"), Appended::Failed { notice: Some(_), .. }), "the first failure");
    history.commit("e1", "https://b.test/", true, 2);
    assert!(matches!(history.end("e1"), Appended::Failed { notice: None, .. }), "reported once");
    std::fs::remove_file(&dir).unwrap();
    history.commit("e1", "https://c.test/", true, 3);
    assert!(matches!(history.end("e1"), Appended::Written(_)));
    let urls: Vec<String> = visits(&hist_text(&dir).unwrap()).iter().map(|t| t["url"].as_str().unwrap().to_string()).collect();
    assert_eq!(urls, ["https://c.test/"]);
    std::fs::remove_dir_all(&base).unwrap();
}
```

## Trust

These tests check the bar's side of the trust switch (D154): trust is one
switch for the whole open web (levels 2 and 3), shown by the shield. It is
main's to hold and to flip (`main.md`, "Trust"). The switch itself is kept
in the navigator's file (D227, below), not by the bar. They are written
before the code (M4, T17), against this shape:

- `Ui::bar(page, trusted, forced)` is the bar's state with the switch as
  `trusted`, a plain `bool`: the shield shows it whatever is focused, a web
  page, a terminal, the launcher or the empty view. It is never greyed
  (D154, changing D121's "nothing to trust").
- The bar's toggle message is `{"type":"toggle-trust"}`, with no fields:
  it flips the switch, and names nothing.
- The bar no longer confirms the states it has applied: the shield has no
  hold (D154, removing D130 and D140's hold), so `shown` is not a message.
- `Clock` is the one place the shipped browser reads a clock
  (`tests/no_timers.rs`): `Clock::unix_nanos()` and `Clock::unix_secs()`
  are wall-clock stamps. With the hold gone, nothing reads the steady clock.

The integration scenarios `trust-switch`, `trust-switch-popups` and
`trust-switch-loads` check the switch through main.

### The shield shows the switch, whatever is focused

The bar's state carries the switch for every kind of focused page, and for
none, as the bar's page reads it: a JSON `true` or `false` in `trusted`,
never `null`, which the page took for a greyed shield (D121, now gone,
D154). A web page's own address, http or not, changes nothing of it. This
fails if the switch is lost or derived from what is focused for any of
them, or sent as anything but a boolean.

```rust
#[test]
fn the_shield_shows_the_switch_whatever_is_focused() {
    let site = || BarPage { url: "https://site.example/a".into(), ..BarPage::default() };
    for trusted in [false, true] {
        for (what, selected, page) in [
            ("a terminal", Some("r1"), BarPage::default()),
            ("the empty view", None, BarPage::default()),
            ("the launcher", Some("r4"), BarPage::default()),
            ("a web page", Some("r4"), site()),
            ("a local file", Some("r4"), BarPage { url: "file:///tmp/a.html".into(), ..BarPage::default() }),
        ] {
            let mut ui = sample_ui();
            if let Some(r) = selected {
                assert!(ui.rows.select(r));
            }
            let state = ui.bar(page, trusted, false).expect("the first state is sent");
            assert_eq!(state.trusted, trusted, "{what}");
            let sent = serde_json::to_value(&state).expect("the state serializes");
            assert_eq!(sent["trusted"], serde_json::Value::Bool(trusted), "{what}: {sent}");
        }
    }
}
```

Flipping the switch changes the bar's state, so it is sent again even when
nothing else changed. This fails if a flip alone isn't sent.

```rust
#[test]
fn a_flip_alone_is_sent_to_the_bar() {
    let mut ui = sample_ui();
    assert!(ui.bar(BarPage::default(), false, false).is_some());
    assert!(ui.bar(BarPage::default(), false, false).is_none(), "unchanged");
    assert!(ui.bar(BarPage::default(), true, false).is_some_and(|s| s.trusted), "flipped");
    assert!(ui.bar(BarPage::default(), false, false).is_some_and(|s| !s.trusted), "flipped back");
}
```

### The bar's toggle

The bar's shield sends `toggle-trust`, which names nothing: it flips the
one switch. A message naming an origin, a URL or a state is dropped. This
fails if the message takes fields.

```rust
#[test]
fn the_toggle_message_names_nothing() {
    assert_eq!(parse(r#"{"type":"toggle-trust"}"#), Some(ChromeMessage::ToggleTrust {}));
    for raw in [
        r#"{"type":"toggle-trust","origin":"https://evil.example"}"#,
        r#"{"type":"toggle-trust","url":"https://evil.example/"}"#,
        r#"{"type":"toggle-trust","trusted":true}"#,
        r#"{"type":"toggle-trust","level":1}"#,
        r#"{"type":"trust","origin":"https://evil.example"}"#,
    ] {
        assert_eq!(parse(raw), None, "{raw}");
    }
}
```

### No hold, so no confirmation

The shield changes only when the user clicks it (D154), so there is no
hold, and the bar's confirmation of the states it applied, which the hold
ran from, is gone: `shown` is dropped like any message the bar may not
send, and so is the older `field-changed`. This fails if either is still
read.

```rust
#[test]
fn the_bar_sends_no_confirmation() {
    for raw in [r#"{"type":"shown","seq":7}"#, r#"{"type":"shown"}"#, r#"{"type":"field-changed"}"#] {
        assert_eq!(parse(raw), None, "{raw}");
    }
}
```

### The clock

The wall-clock stamps are after 2020. This fails if a stamp is read from
the wrong epoch.

```rust
#[test]
fn the_wall_clock_stamps_are_since_the_epoch() {
    assert!(Clock::unix_secs() > 1_577_836_800.0, "{}", Clock::unix_secs());
    assert!(Clock::unix_nanos() > 1_577_836_800_000_000_000);
}
```

## The downloads list

The list holds downloads newest first, keeps what the engine last said of
each, and an ended download stays as it ended: events after its end, or
for a download it never heard start, change nothing. This fails if new
downloads go last, a late event revives an ended download (a cancelled
download reported finished), or an unknown download is added.

```rust
#[test]
fn downloads_are_listed_newest_first_and_stay_as_they_ended() {
    use std::path::PathBuf;
    let mut list = DownloadList::default();
    assert!(list.apply(1, DownloadEvent::Started));
    assert!(list.apply(2, DownloadEvent::Started));
    assert!(list.apply(1, DownloadEvent::Saving(PathBuf::from("/d/a.txt"))));
    assert!(list.apply(1, DownloadEvent::Progress { received: 5, total: Some(10) }));
    assert!(!list.apply(1, DownloadEvent::Progress { received: 5, total: Some(10) }), "unchanged");
    assert!(list.apply(1, DownloadEvent::State(DownloadState::Cancelled)));
    assert!(!list.apply(1, DownloadEvent::State(DownloadState::Finished)), "stays cancelled");
    assert!(!list.apply(1, DownloadEvent::Progress { received: 10, total: Some(10) }), "no progress after the end");
    assert!(!list.apply(9, DownloadEvent::State(DownloadState::Finished)), "never started");
    let state = list.state(false);
    assert_eq!(state.items.iter().map(|i| i.id.as_str()).collect::<Vec<_>>(), ["d2", "d1"]);
    let first = &state.items[1];
    assert_eq!((first.name.as_deref(), first.path.as_deref()), (Some("a.txt"), Some("/d/a.txt")));
    assert_eq!((first.state, first.received, first.total), (DownloadState::Cancelled, 5, Some(10)));
}
```

A download the engine fails because it can't make or write the file is
failed with its reason in words, from each engine's own error:
WebKit's "cannot create file" and "cannot open file" (`NSURLErrorDomain`
-3000 and -3001; -3000 is what macOS gave when it refused WebKit the
Downloads folder, B134) and WebKitGTK's destination error
(`WebKitDownloadError` 401, which the `download-unwritable` scenario
sees). Any other error, a connection cut (-1005, WebKitGTK's network
error 499) or a cancel (-999, 400) among them, or the same code in
another domain, isn't one, so the download ends as before (paused where
WebKit can resume it). A failure with its reason ends the item failed,
with the reason, and nothing after changes it. This fails if a cut
connection is taken for a file that couldn't be made (it would lose its
Resume), if -3000 is missed (it would show paused, with a Resume that
can't work), or if the reason doesn't reach the item.

A download WebKit ends early follows one rule (`ended_early`), which
the macOS wrapper takes before anything can pause the download: a
failure the list says in words fails it, with the reason, whether or not
WebKit gave resume data (the -3000 of B134 comes with resume data); with
no such failure, resume data pauses it; with neither, it ends as the
engine reports. This fails if resume data is weighed before the failure
(the -3000 case would be paused again, with a Resume that can't work),
or a cut connection with resume data stops being paused.

```rust
#[test]
fn a_start_failure_with_resume_data_fails_and_is_not_paused() {
    let start = DownloadFailure::from_webkit("NSURLErrorDomain", -3000);
    assert_eq!(ended_early(None, start.clone(), true), EndedEarly::Failed(DownloadFailure::Unwritable));
    assert_eq!(ended_early(None, start, false), EndedEarly::Failed(DownloadFailure::Unwritable));
    let cut = DownloadFailure::from_webkit("NSURLErrorDomain", -1005);
    assert_eq!(ended_early(None, cut.clone(), true), EndedEarly::Paused);
    assert_eq!(ended_early(None, cut, false), EndedEarly::AsReported);
}
```

A download WebKit ends while macOS is still being asked about its
folder (the Mac run of 2026-12-24: nobody answered, and WebKit timed
the request out, -1001, with no resume data) failed because of that
wait: it is failed as `Unanswered`, naming the folder, whatever the
error and whether or not resume data came, never a bare Failed or
paused. Its reason says it ended while macOS asked, not that it timed
out, and its notice offers System Settings and a way out. Once the
question is answered (no folder being asked about), the same errors
follow the rule above. This fails if the wait is weighed after the
error (the timeout would be a bare Failed again, or a cut connection
paused with no file), if the reason or notice loses the folder, or if
the notice loses its way to System Settings.

```rust
#[test]
fn a_download_ended_while_its_folder_was_asked_about_says_so() {
    let unanswered = EndedEarly::Failed(DownloadFailure::Unanswered("Downloads".into()));
    let timeout = DownloadFailure::from_webkit("NSURLErrorDomain", -1001);
    assert_eq!(timeout, None, "control: a timeout is no failure of its own");
    assert_eq!(ended_early(Some("Downloads"), timeout.clone(), false), unanswered);
    assert_eq!(ended_early(Some("Downloads"), None, true), unanswered, "resume data or not");
    assert_eq!(ended_early(Some("Downloads"), Some(DownloadFailure::Unwritable), true), unanswered);
    assert_eq!(ended_early(None, timeout, false), EndedEarly::AsReported, "answered: as before");
    assert_eq!(
        DownloadFailure::Unanswered("Downloads".into()).reason(),
        "The download ended while macOS was asking whether Mako may save to Downloads."
    );
    assert_eq!(DownloadFailure::folder_name(std::path::Path::new("/Users/a/Downloads")), "Downloads");

    let mut list = DownloadList::default();
    list.apply(1, DownloadEvent::Started);
    list.apply(1, DownloadEvent::Asking { name: "report.pdf".into(), folder: "Downloads".into() });
    assert!(list.apply(1, DownloadEvent::Failed(DownloadFailure::Unanswered("Downloads".into()))));
    assert!(!list.apply(1, DownloadEvent::Failed(DownloadFailure::NotAllowed("Downloads".into()))), "a late answer changes nothing");
    let item = &list.state(true).items[0];
    assert_eq!((item.name.as_deref(), item.path.as_deref(), item.state), (Some("report.pdf"), None, DownloadState::Failed));
    assert_eq!(item.reason.as_deref(), Some("The download ended while macOS was asking whether Mako may save to Downloads."));

    let kind = NoticeKind::DownloadUnanswered("Downloads".into());
    assert_eq!(kind.title(), "A download ended while macOS asked");
    assert!(kind.detail().starts_with("The download ended while macOS was asking whether Mako may save to Downloads."));
    assert!(kind.detail().contains("System Settings, Privacy & Security, Files and Folders"));
    assert_eq!(kind.actions(), &[NoticeAction::PrivacySettings, NoticeAction::Dismiss]);
    assert!(!kind.has_condition());
}
```

A download waiting while macOS asks about its folder has no file yet:
it is named by the site's suggested name alone (`Asking`), with no path,
so the list never claims as its file one that may be another's, and
it says which folder it waits on. Deciding its file ends the wait, and
so does its end, refused or otherwise. This fails if a name sets a path,
the wait outlives the file being decided or the download's end, or an
event after the end changes it.

```rust
#[test]
fn a_download_with_no_file_is_named_without_a_path() {
    use std::path::PathBuf;
    let asking = |name: &str| DownloadEvent::Asking { name: name.into(), folder: "Downloads".into() };
    let mut list = DownloadList::default();
    list.apply(1, DownloadEvent::Started);
    assert!(list.apply(1, asking("report.pdf")));
    let item = &list.state(true).items[0];
    assert_eq!((item.name.as_deref(), item.path.as_deref(), item.waiting.as_deref()), (Some("report.pdf"), None, Some("Downloads")));
    assert!(list.apply(1, DownloadEvent::Failed(DownloadFailure::NotAllowed("Downloads".into()))));
    assert!(!list.apply(1, asking("other.pdf")), "nothing after the end");
    let item = &list.state(true).items[0];
    assert_eq!((item.name.as_deref(), item.path.as_deref(), item.waiting.as_deref()), (Some("report.pdf"), None, None));

    list.apply(2, DownloadEvent::Started);
    list.apply(2, asking("a.pdf"));
    assert!(list.apply(2, DownloadEvent::Saving(PathBuf::from("/d/a (1).pdf"))));
    let item = &list.state(true).items[0];
    assert_eq!((item.name.as_deref(), item.waiting.as_deref()), (Some("a (1).pdf"), None), "placed: no longer waiting");
    list.apply(3, DownloadEvent::Started);
    list.apply(3, asking("b.pdf"));
    list.apply(3, DownloadEvent::State(DownloadState::Cancelled));
    assert_eq!(list.state(true).items[0].waiting, None, "cancelled: no longer waiting");
}
```

```rust
#[test]
fn a_file_the_engine_cant_make_fails_with_its_reason() {
    let unwritable = Some(DownloadFailure::Unwritable);
    assert_eq!(DownloadFailure::from_webkit("NSURLErrorDomain", -3000), unwritable);
    assert_eq!(DownloadFailure::from_webkit("NSURLErrorDomain", -3001), unwritable);
    for code in [-999, -1001, -1005, -1009, -3002, -3003, -3006, 0] {
        assert_eq!(DownloadFailure::from_webkit("NSURLErrorDomain", code), None, "{code}");
    }
    assert_eq!(DownloadFailure::from_webkit("WebKitErrorDomain", -3000), None);
    assert_eq!(DownloadFailure::from_webkitgtk("WebKitDownloadError", 401), unwritable);
    for code in [400, 499, 0] {
        assert_eq!(DownloadFailure::from_webkitgtk("WebKitDownloadError", code), None, "{code}");
    }
    assert_eq!(DownloadFailure::from_webkitgtk("g-io-error-quark", 401), None);
    assert_eq!(DownloadFailure::Unwritable.reason(), "The file couldn't be saved in the downloads folder.");

    let mut list = DownloadList::default();
    list.apply(1, DownloadEvent::Started);
    assert!(list.apply(1, DownloadEvent::Failed(DownloadFailure::Unwritable)));
    assert!(!list.apply(1, DownloadEvent::State(DownloadState::Paused)), "stays failed");
    let item = &list.state(true).items[0];
    assert_eq!((item.state, item.reason.as_deref()), (DownloadState::Failed, Some("The file couldn't be saved in the downloads folder.")));
    list.apply(2, DownloadEvent::Started);
    list.apply(2, DownloadEvent::State(DownloadState::Failed));
    assert_eq!(list.state(true).items[0].reason, None, "a failure the engine gave no reason for has none");
}
```

macOS refusing Mako the folder (B134) is told from the error of Mako's
own look in it (`from_folder_check`): "Operation not permitted"
(`EPERM`, which macOS's privacy protection gives) is a refusal, naming
the folder by its own name; "Permission denied" (`EACCES`, the folder's
own permissions) and a folder that isn't there are not, so the download
goes ahead and fails, if it must, as the engine says. A refusal's
reason is "Mako isn't allowed to save to Downloads.", and its notice
names the folder too, says where to allow Mako, and has two answers:
Open System Settings, and Dismiss, since it has no condition to take it
away and can't be acknowledged; either removes it, and it is never one
of the notices Acknowledge all clears. This fails if the file's own
permissions are taken for macOS's refusal, the folder isn't named, the
notice loses its way to System Settings or its way out, or a refusal
reaches the list without its reason.

```rust
#[test]
fn a_folder_macos_refuses_fails_in_words_with_a_way_forward() {
    use std::io::Error;
    use std::path::Path;
    let downloads = Path::new("/Users/a/Downloads");
    let refused = DownloadFailure::from_folder_check(downloads, &Error::from_raw_os_error(1));
    assert_eq!(refused, Some(DownloadFailure::NotAllowed("Downloads".into())));
    assert_eq!(refused.unwrap().reason(), "Mako isn't allowed to save to Downloads.");
    assert_eq!(DownloadFailure::from_folder_check(downloads, &Error::from_raw_os_error(13)), None, "EACCES");
    assert_eq!(DownloadFailure::from_folder_check(downloads, &Error::from_raw_os_error(2)), None, "ENOENT");
    let gone = std::env::temp_dir().join("mako-no-such-folder-for-a-download");
    let error = std::fs::read_dir(&gone).expect_err("not there");
    assert_eq!(DownloadFailure::from_folder_check(&gone, &error), None, "a real look at a folder that isn't there");
    assert_eq!(
        DownloadFailure::from_folder_check(Path::new("/"), &Error::from_raw_os_error(1)),
        Some(DownloadFailure::NotAllowed("/".into())),
        "a folder with no name of its own is named by its path"
    );

    let mut list = DownloadList::default();
    list.apply(1, DownloadEvent::Started);
    assert!(list.apply(1, DownloadEvent::Failed(DownloadFailure::NotAllowed("Desktop".into()))));
    let item = &list.state(true).items[0];
    assert_eq!((item.state, item.reason.as_deref()), (DownloadState::Failed, Some("Mako isn't allowed to save to Desktop.")));

    let kind = NoticeKind::DownloadNotAllowed("Downloads".into());
    assert_eq!(kind.title(), "A download wasn't allowed");
    assert_eq!(
        kind.detail(),
        "Mako isn't allowed to save to Downloads. Allow Mako in System Settings, Privacy & Security, Files and Folders, then download again."
    );
    assert_eq!(kind.actions(), &[NoticeAction::PrivacySettings, NoticeAction::Dismiss]);
    assert_eq!(kind.label(NoticeAction::PrivacySettings), "Open System Settings");
    assert_eq!(kind.label(NoticeAction::Dismiss), "Dismiss");
    assert!(!kind.has_condition() && kind.relevant(&NoticeConditions::default()));
    let mut notices = Notices::default();
    let id = notices.add(kind.clone(), "09:00".into()).expect("added");
    assert!(!notices.acknowledge(id) && notices.acknowledge_all() == 0, "answered, not acknowledged");
    assert_eq!(notices.act(id, NoticeAction::OpenLink), None, "only its own answers");
    assert_eq!(notices.act(id, NoticeAction::PrivacySettings), Some(NoticeAction::PrivacySettings));
    let id = notices.add(kind, "09:01".into()).expect("added again");
    assert_eq!(notices.act(id, NoticeAction::Dismiss), Some(NoticeAction::Dismiss));
    assert_eq!(notices.count(), 0);
    assert_eq!(serde_json::to_value([NoticeAction::PrivacySettings, NoticeAction::Dismiss]).unwrap(), serde_json::json!(["privacy-settings", "dismiss"]));
}
```

What the Downloads tab is sent is the list and whether a download can
be paused, nothing more: whether the pane is open is the browser's, and
the page has no use for it (T3's review). This fails if the state
carries a field the tab doesn't read.

```rust
#[test]
fn the_panel_is_sent_the_list_and_nothing_more() {
    let mut list = DownloadList::default();
    list.apply(1, DownloadEvent::Started);
    let sent = serde_json::to_value(list.state(true)).unwrap();
    let mut keys: Vec<&str> = sent.as_object().unwrap().keys().map(String::as_str).collect();
    keys.sort();
    assert_eq!(keys, ["items", "pause"]);
}
```

A download's id in a message from the right pane's Downloads tab is only
ever `d` and a number the list could have given, so `cancel-download`,
`pause-download` and `resume-download` carry nothing else into Rust. The
right pane is a view of its own, with a message set of its own: it may
also say it is ready, show a tab (`show-tab`, Notices or Downloads and
nothing else) and ask to close (`close`, its Escape). The bar has none of
a download's controls, so it can't send them; it opens and closes the
right pane with the bell (`toggle-right-pane`), which names no tab, and
no longer sends the old Downloads button's messages (`toggle-downloads`,
`close-downloads`) or the old bell's (`toggle-notices`). This fails if
the id check is loosened or dropped, a message stops carrying the id's
number, the bar still takes a download's controls or the old buttons'
messages, or either view takes a field it shouldn't.

```rust
#[test]
fn cancel_download_takes_only_a_download_id() {
    assert_eq!(download_id("d1"), Some(1));
    assert_eq!(download_id("d9999999999999999999"), Some(9_999_999_999_999_999_999));
    for bad in ["", "d", "d0", "d01", "e1", "e2", "../x", "d1x", "d-1", "D1", " d1", "d99999999999999999999"] {
        assert_eq!(download_id(bad), None, "{bad:?}");
    }
    let cancel = r#"{"type":"cancel-download","id":"d7"}"#;
    assert_eq!(parse_notices(cancel), Some(NoticesMessage::CancelDownload { id: 7 }));
    assert_eq!(parse_notices(r#"{"type":"cancel-download","id":"../x"}"#), None);
    assert_eq!(parse_notices(r#"{"type":"cancel-download","id":7}"#), None, "an id is the list's text, not a bare number");
    assert_eq!(parse_notices(r#"{"type":"pause-download","id":"d2"}"#), Some(NoticesMessage::PauseDownload { id: 2 }));
    assert_eq!(parse_notices(r#"{"type":"resume-download","id":"d3"}"#), Some(NoticesMessage::ResumeDownload { id: 3 }));
    assert_eq!(parse_notices(r#"{"type":"resume-download","id":"e2"}"#), None);
    assert_eq!(parse_notices(r#"{"type":"show-tab","tab":"downloads"}"#), Some(NoticesMessage::ShowTab { tab: RightTab::Downloads }));
    assert_eq!(parse_notices(r#"{"type":"show-tab","tab":"notices"}"#), Some(NoticesMessage::ShowTab { tab: RightTab::Notices }));
    for bad in [r#"{"type":"show-tab","tab":"history"}"#, r#"{"type":"show-tab"}"#, r#"{"type":"show-tab","tab":"notices","seq":1}"#] {
        assert_eq!(parse_notices(bad), None, "{bad}");
    }
    assert_eq!(parse_notices(r#"{"type":"close","id":"d1"}"#), None);
    assert_eq!(parse_notices(r#"{"type":"toggle-right-pane"}"#), None, "the pane has no button of the bar's");
    assert_eq!(parse_notices(r#"{"type":"navigate","input":"x"}"#), None, "nor the bar's other messages");
    assert_eq!(parse(cancel), None, "the bar has no download's controls");
    assert_eq!(parse(r#"{"type":"pause-download","id":"d2"}"#), None);
    assert_eq!(parse(r#"{"type":"toggle-right-pane"}"#), Some(ChromeMessage::ToggleRightPane {}));
    assert_eq!(parse(r#"{"type":"toggle-right-pane","tab":"downloads"}"#), None, "the bell names no tab");
    for gone in ["toggle-downloads", "close-downloads", "toggle-notices"] {
        assert_eq!(parse(&format!(r#"{{"type":"{gone}"}}"#)), None, "{gone}: the old buttons' messages are gone");
    }
}
```

What the bell draws of the downloads (`DownloadList::progress`): nothing
with no download going on (none yet, or every one ended); otherwise how
much has arrived, in thousandths, of the downloads running or paused
whose size the server gave, all of them as one; 0 while none has a
size. This fails if an ended download still shows, a download of
unknown size skews the part, or several aren't summed.

```rust
#[test]
fn the_bell_draws_the_downloads_going_on() {
    let mut list = DownloadList::default();
    assert_eq!(list.progress(), None, "none yet");
    list.apply(1, DownloadEvent::Started);
    assert_eq!(list.progress(), Some(0), "started, its size not known");
    list.apply(1, DownloadEvent::Progress { received: 250, total: Some(1000) });
    assert_eq!(list.progress(), Some(250));
    list.apply(2, DownloadEvent::Started);
    list.apply(2, DownloadEvent::Progress { received: 5000, total: None });
    assert_eq!(list.progress(), Some(250), "one of unknown size neither fills nor empties it");
    list.apply(3, DownloadEvent::Started);
    list.apply(3, DownloadEvent::Progress { received: 750, total: Some(1000) });
    assert_eq!(list.progress(), Some(500), "two of known size as one: 1000 of 2000");
    list.apply(3, DownloadEvent::State(DownloadState::Paused));
    assert_eq!(list.progress(), Some(500), "a paused one is still going on");
    list.apply(1, DownloadEvent::State(DownloadState::Finished));
    assert_eq!(list.progress(), Some(750), "an ended one leaves it");
    list.apply(2, DownloadEvent::State(DownloadState::Cancelled));
    list.apply(3, DownloadEvent::State(DownloadState::Failed));
    assert_eq!(list.progress(), None, "every one ended: nothing drawn");
    let mut big = DownloadList::default();
    big.apply(1, DownloadEvent::Started);
    big.apply(1, DownloadEvent::Progress { received: u64::MAX, total: Some(u64::MAX) });
    assert_eq!(big.progress(), Some(1000), "no overflow at the largest sizes");
    let mut ui = Ui::new(Navigator::new(), String::new());
    ui.downloads.apply(1, DownloadEvent::Started);
    ui.downloads.apply(1, DownloadEvent::Progress { received: 1, total: Some(4) });
    assert_eq!(ui.bar(BarPage::default(), false, false).expect("the first state").bell.progress, Some(250), "the bar is sent it");
}
```

The bell opens the right pane at the tab most relevant (the Human,
2026-12-05): Notices while any notice is open, whatever was shown last;
with none, the tab shown last. The `Ui` keeps that tab while the pane is
closed, Notices at the start, and says whether opening or closing it
changed anything; Hide Downloads names the menus' item only while the
pane shows Downloads. This fails if a notice open doesn't win, the last
tab is forgotten on closing, or a change is misreported.

```rust
#[test]
fn the_bell_opens_the_right_pane_at_the_tab_most_relevant() {
    assert_eq!(right_button_tab(0, RightTab::Notices), RightTab::Notices);
    assert_eq!(right_button_tab(0, RightTab::Downloads), RightTab::Downloads);
    assert_eq!(right_button_tab(1, RightTab::Downloads), RightTab::Notices);
    assert_eq!(right_button_tab(3, RightTab::Notices), RightTab::Notices);
    let mut ui = Ui::new(Navigator::new(), String::new());
    assert_eq!((ui.right_open(), ui.right_tab()), (false, RightTab::Notices), "closed, at Notices, at the start");
    let title = |ui: &Ui| ui.menu_items(System::Linux).into_iter().find(|i| i.command == Command::ShowDownloads).unwrap().title;
    assert_eq!(title(&ui), "Show Downloads");
    assert!(ui.open_right(RightTab::Downloads), "opened");
    assert_eq!(title(&ui), "Hide Downloads");
    assert!(!ui.open_right(RightTab::Downloads), "the same again is no change");
    assert!(ui.open_right(RightTab::Notices), "another tab is a change");
    assert_eq!(title(&ui), "Show Downloads", "open, but at Notices");
    assert!(ui.open_right(RightTab::Downloads));
    assert!(ui.close_right() && !ui.close_right());
    assert_eq!(ui.right_tab(), RightTab::Downloads, "the last tab kept while closed");
    assert_eq!(right_button_tab(ui.notices.count(), ui.right_tab()), RightTab::Downloads);
    ui.notices.add(NoticeKind::Refused(Refused::NotAnAddress), "08:31".into());
    assert_eq!(right_button_tab(ui.notices.count(), ui.right_tab()), RightTab::Notices, "a notice open wins");
}
```

The right pane (the Human, 2026-12-04 and 2026-12-05) floats over the
right edge of the page area, the same on either tab: `NOTICES_WIDTH`, the Sidebar's width, at the window's
right edge, below the bar, as tall as the Sidebar. Opening it moves
nothing: the bar, the Sidebar, the content area, the pages and the
dividers are where they are with it closed, with the Sidebar open or not,
at the minimum width too (where, beside the Sidebar, it covers all of
the page area). A divider's drag works in the whole area. The bar's last
button is the bell, the one button for Notices and Downloads: the field
ends three buttons before the bar's end (the shield, ☰ or the gear, and
the bell).
This fails if the pane pushes or narrows the pages, or is placed
anywhere but the right edge.

```rust
#[test]
fn the_notice_pane_floats_over_the_pages_on_the_right() {
    assert_eq!(NOTICES_WIDTH, PANE_WIDTH);
    assert_eq!(BAR_INSET, 8, "the bar's own padding at its right end (index.html's nav)");
    assert_eq!(FIELD_RIGHT, BAR_INSET + 3 * BUTTON_STEP + 4, "the shield, ☰ and the bell, and the field's margin (index.html)");
    let rows = vec![row("r1", page("p1", Kind::Page), Some(page("p2", Kind::Page)))];
    let mut ui = Ui::new(Navigator::from_rows(rows), String::new());
    ui.rows.select("r1");
    for (w, h) in [(1200, 800), (MIN_WIDTH, MIN_HEIGHT), (900, 500), (10, 10)] {
        for pane in [false, true] {
            if ui.pane_open() != pane {
                ui.toggle_pane();
            }
            ui.close_right();
            let closed = ui.layout(w, h);
            assert_eq!(closed.notices, None);
            assert!(ui.open_right(RightTab::Notices));
            let open = ui.layout(w, h);
            assert!(ui.open_right(RightTab::Downloads));
            assert_eq!(ui.layout(w, h), open, "{w}x{h} {pane}: the same place on either tab");
            let n = open.notices.expect("open: placed");
            let (ww, hh) = (w.max(MIN_WIDTH), h.max(MIN_HEIGHT));
            assert_eq!(n, Rect { x: ww - NOTICES_WIDTH, y: BAR_HEIGHT, width: NOTICES_WIDTH, height: hh - BAR_HEIGHT }, "{w}x{h} {pane}");
            assert_eq!(n, notices_panel(w, h));
            assert_eq!(Arrangement { notices: None, ..open }, closed, "{w}x{h} {pane}: nothing else moves");
        }
    }
    assert!(ui.pane_open());
    let tight = ui.layout(MIN_WIDTH, MIN_HEIGHT);
    assert_eq!((tight.area.x, tight.area.width), (PANE_WIDTH, MIN_WIDTH - PANE_WIDTH), "the pages keep their width");
    assert_eq!(tight.notices.map(|r| (r.x, r.width)), Some((tight.area.x, tight.area.width)), "covering all of the area");
    ui.toggle_pane();
    assert_eq!(ui.layout(1200, 800).notices, Some(Rect { x: 900, y: BAR_HEIGHT, width: 300, height: 800 - BAR_HEIGHT }));
    assert!(ui.drag_divider(1200, 0, 2000.0), "a drag in the whole area");
    let a = ui.layout(1200, 800);
    assert_eq!(a.pages[1].width, MIN_PAGE_WIDTH);
    assert_eq!(a.pages[1].x + a.pages[1].width, 1200, "the right page ends at the window's edge, under the pane");
    assert!(ui.close_right() && !ui.close_right());
    assert_eq!(ui.layout(1200, 800).notices, None);
    assert_eq!(arrange(1200, 800, false, Content::Single).notices, None, "arrange gives it no place");
}
```

The error page may only say it is ready. This fails if it takes a field
it shouldn't.

```rust
#[test]
fn the_error_page_messages() {
    assert_eq!(parse_error_page(r#"{"type":"ready"}"#), Some(ErrorPageMessage::Ready {}));
    assert_eq!(parse_error_page(r#"{"type":"ready","x":1}"#), None);
    assert_eq!(parse_error_page(r#"{"type":"back"}"#), None);
    assert_eq!(parse_error_page(r#"{"type":"navigate","input":"example.com"}"#), None);
}
```

A download's file name is plain only if it names a file directly in its
folder: not empty, not `.` or `..`, and with no separator, or a NUL, in
it. Trailing separators and `.` are what a path can carry while its
parent still reads as the folder, so they are tried too (D123). This
fails if any of these is let through, or a plain name refused.

```rust
#[test]
fn a_plain_file_name_is_one_name_in_its_folder() {
    use std::ffi::OsStr;
    for plain in ["a.txt", "download", "download (1)", " (1)..", ".hidden", "a..b", "ub_ctl_[31m-red.txt"] {
        assert!(plain_file_name(OsStr::new(plain)), "{plain:?}");
    }
    for not in ["", ".", "..", "x/", "x/.", "./x", "a/b", "/", "a\0b"] {
        assert!(!plain_file_name(OsStr::new(not)), "{not:?}");
    }
}
```

## A dialog's text

A dialog shows at most `DIALOG_TEXT_MAX` characters of a page's words,
2,000, then "…" (M5's Q34 and Q38). Text of that length or less is shown as it is; longer
text is cut after that many characters, so a character that takes several
bytes in UTF-8 is never split (`é`, two bytes, and `😀`, four, are placed
across the cut). This fails if short text is changed, long text isn't cut
or has no "…", the cut falls inside a character, which would panic, or
the cap is other than the Human's 2,000.

```rust
#[test]
fn a_dialog_shows_at_most_its_cap_of_a_pages_words() {
    assert_eq!(DIALOG_TEXT_MAX, 2_000);
    assert_eq!(dialog_text(&"a".repeat(2_001)), format!("{}…", "a".repeat(2_000)));
    assert_eq!(dialog_text("Leave this page?"), "Leave this page?");
    assert_eq!(dialog_text(""), "");
    let full = "a".repeat(DIALOG_TEXT_MAX);
    assert_eq!(dialog_text(&full), full, "exactly the cap is not cut");
    let long = "a".repeat(DIALOG_TEXT_MAX + 1);
    assert_eq!(dialog_text(&long), format!("{full}…"));
    let huge = "b".repeat(1 << 20);
    let shown = dialog_text(&huge);
    assert_eq!(shown.chars().count(), DIALOG_TEXT_MAX + 1);
    assert!(shown.ends_with('…'));
    for wide in ["é", "😀"] {
        let text = format!("{}{wide}{wide}tail", "a".repeat(DIALOG_TEXT_MAX - 1));
        assert_eq!(dialog_text(&text), format!("{}{wide}…", "a".repeat(DIALOG_TEXT_MAX - 1)), "{wide}");
    }
}
```

## A dialog's lines

`dialog_lines` breaks the page's words into lines of at most
`DIALOG_LINE_MAX` characters, so that no stretch without a line break is
longer: each line ends after the last space or `/` that fits on it, or,
with neither, at the line's length (M5's dialog-text rulings). `pieces` is
what it should give: the pieces joined by line breaks, and `a` is a
stretch of letters with no space or `/`.

```rust
fn pieces(parts: &[String]) -> String {
    parts.join("\n")
}
```

```rust
fn a(k: usize) -> String {
    "a".repeat(k)
}
```

A line that would be longer than the line's length ends after its last
space, or its last `/`, whichever comes later, and what follows starts the
next line; a space or `/` that is the line's last character ends it
there. This fails if a long stretch is left whole, if a line ends before
its last space or `/`, or after it, or at a space or `/` that doesn't fit.

```rust
#[test]
fn a_dialogs_line_ends_after_its_last_space_or_slash() {
    let n = DIALOG_LINE_MAX;
    let text = format!("{} {}", a(n - 5), a(10));
    assert_eq!(dialog_lines(&text), pieces(&[format!("{} ", a(n - 5)), a(10)]), "after a space");
    let text = format!("{}/{}", a(n - 10), a(20));
    assert_eq!(dialog_lines(&text), pieces(&[format!("{}/", a(n - 10)), a(20)]), "after a /");
    let text = format!("{} {}/{}", a(40), a(40), a(30));
    assert_eq!(dialog_lines(&text), pieces(&[format!("{} {}/", a(40), a(40)), a(30)]), "the / is the later");
    let text = format!("{}/{} {}", a(40), a(40), a(30));
    assert_eq!(dialog_lines(&text), pieces(&[format!("{}/{} ", a(40), a(40)), a(30)]), "the space is the later");
    let text = format!("{} {}", a(n - 1), a(5));
    assert_eq!(dialog_lines(&text), pieces(&[format!("{} ", a(n - 1)), a(5)]), "the space ends the line");
    let text = format!("{} {}", a(n), a(5));
    assert_eq!(dialog_lines(&text), pieces(&[a(n), format!(" {}", a(5))]), "a space that doesn't fit");
    let prose = "ab ".repeat(n);
    let per = n / 3;
    let mut lines = vec!["ab ".repeat(per); n / per];
    if !n.is_multiple_of(per) {
        lines.push("ab ".repeat(n % per));
    }
    assert_eq!(dialog_lines(&prose), pieces(&lines), "prose: each full line ends after its last space");
}
```

A stretch of more than the line's length with no space or `/` in a line
is broken at the line's length, on a character (a Unicode scalar value):
a letter and a combining mark after it can be parted, as Chromium parts
them in its own dialogs on Linux. This fails if such a stretch is left
whole or broken anywhere else.

```rust
#[test]
fn a_dialogs_line_with_no_space_or_slash_ends_at_its_length() {
    let n = DIALOG_LINE_MAX;
    assert_eq!(dialog_lines(&a(n + 1)), pieces(&[a(n), a(1)]));
    assert_eq!(dialog_lines(&a(2 * n + 50)), pieces(&[a(n), a(n), a(50)]));
    let text = format!("{}e\u{301}bc", a(n - 1));
    assert_eq!(dialog_lines(&text), pieces(&[format!("{}e", a(n - 1)), "\u{301}bc".into()]));
    let wide = "漢😀".repeat(n);
    let shown = dialog_lines(&wide);
    assert_eq!(shown.split('\n').map(|l| l.chars().count()).collect::<Vec<_>>(), [n, n]);
    let text = format!("{} {}", a(10), a(2 * n));
    assert_eq!(dialog_lines(&text), pieces(&[format!("{} ", a(10)), a(n), a(n)]), "the space is in the first line only");
}
```

No line is ever longer than the line's length, whatever the words, and
breaking adds line breaks and nothing else. This fails if any line of
these texts is longer, or if a character of the page's is dropped, added
or moved.

```rust
#[test]
fn a_dialogs_lines_are_never_longer_than_its_line() {
    let n = DIALOG_LINE_MAX;
    let url = format!("https://www.example.com/{}?q={}", "segment-of-a-long-address/".repeat(40), "x".repeat(300));
    let texts = [
        a(10 * n + 3),
        "ab ".repeat(500),
        url,
        "/".repeat(3 * n + 1),
        " ".repeat(3 * n + 1),
        "漢字かな交じり文😀👍🏽éñ 한국어 \u{915}\u{94d}\u{937}e\u{301}🇫🇷 ".repeat(200),
        format!("{} {}/{}", a(3 * n), a(n / 2), a(3 * n)),
    ];
    for text in texts {
        let shown = dialog_lines(&text);
        assert_eq!(shown.replace('\n', ""), text);
        assert!(shown.split('\n').all(|l| l.chars().count() <= n), "{text:?}");
    }
}
```

Text with no stretch longer than the line is given back as it is, and so
are its own line breaks: each of the four that end a line in a text view
(`\n`, `\r`, `\r\n` and the paragraph separator, U+2029) starts the count
again. The line separator, U+2028, doesn't: GTK keeps it inside its line.
This fails if short text is changed, a break of the page's own is moved
or doubled, or a break doesn't start the count again.

```rust
#[test]
fn a_dialogs_short_stretches_and_own_line_breaks_are_left_as_they_are() {
    let n = DIALOG_LINE_MAX;
    let full = a(n);
    let spaced = format!("{} {}", a(n / 2), a(n / 2 - 1));
    for text in ["", "Leave this page?", "one\ntwo\n\nthree\n", &full, &spaced] {
        assert_eq!(dialog_lines(text), text);
    }
    for sep in ["\n", "\r", "\r\n", "\u{2029}", "\n\n"] {
        let text = format!("{full}{sep}{full}{sep}{spaced}");
        assert_eq!(dialog_lines(&text), text, "{sep:?}");
    }
    let text = format!("{full}\u{2028}b");
    assert_eq!(dialog_lines(&text), format!("{full}\n\u{2028}b"));
}
```

A space or `/` on a line the page ended itself is forgotten with that
line: a long stretch after the page's own break is broken at the line's
length, counted from the break, as if the earlier line weren't there.
This fails if a space or `/` from before the page's break is used to end
a later line (which would put the break in the wrong place, or make a
line longer than the line's length).

```rust
#[test]
fn a_dialogs_own_line_break_forgets_the_spaces_before_it() {
    let n = DIALOG_LINE_MAX;
    for before in ["ab ", "ab/", "a b/c", " "] {
        for sep in ["\n", "\r", "\r\n", "\u{2029}"] {
            let text = format!("{before}{sep}{}", a(n + n / 2));
            assert_eq!(dialog_lines(&text), format!("{before}{sep}{}\n{}", a(n), a(n / 2)), "{before:?} {sep:?}");
        }
    }
}
```

A line is 100 characters at most, as ruled (M5's dialog-text ruling),
not some other length. This fails if `DIALOG_LINE_MAX` is changed from
100, or if 100 unbroken letters are broken or 101 are not.

```rust
#[test]
fn a_dialogs_line_is_100_characters_at_most() {
    assert_eq!(DIALOG_LINE_MAX, 100);
    let hundred = "a".repeat(100);
    assert_eq!(dialog_lines(&hundred), hundred);
    assert_eq!(dialog_lines(&"a".repeat(101)), format!("{hundred}\na"));
    let spaced = format!("{} {}", "a".repeat(98), "b".repeat(5));
    assert_eq!(dialog_lines(&spaced), format!("{} \n{}", "a".repeat(98), "b".repeat(5)));
}
```

Breaking comes after the cap: the page's characters shown are still at
most `DIALOG_TEXT_MAX` then "…", in the order given. This fails if the
cap no longer holds once the text is broken.

```rust
#[test]
fn a_dialogs_lines_keep_its_cap() {
    let n = DIALOG_LINE_MAX;
    for huge in ["b".repeat(1 << 20), "word ".repeat(1 << 18)] {
        let shown = dialog_lines(&dialog_text(&huge));
        assert_ne!(shown, dialog_text(&huge), "the capped text is broken too");
        assert_eq!(shown.replace('\n', ""), dialog_text(&huge));
        assert_eq!(shown.chars().filter(|&c| c != '\n').count(), DIALOG_TEXT_MAX + 1);
        assert!(shown.ends_with('…'));
        assert!(shown.split('\n').all(|l| l.chars().count() <= n));
    }
}
```

Only a space or `/` ends a line early: a hyphen, a tab, a no-break
space or any other character doesn't, so a 150-character stretch of
them breaks at exactly 100. This fails if any other character is taken
as a place to break.

```rust
#[test]
fn only_a_space_or_a_slash_ends_a_dialogs_line_early() {
    for unit in ["a-", "a\t", "a\u{a0}", "a.", "a,", "a?", "a&", "a="] {
        // One letter first, so the character at 100 is a letter and a
        // break after the one at 99 would make a shorter line.
        let stretch = format!("a{}", unit.repeat(75));
        let shown = dialog_lines(&stretch);
        let lines: Vec<&str> = shown.split('\n').collect();
        let first: usize = lines[0].chars().count();
        assert_eq!(first, 100, "{unit:?} is not a break point");
    }
}
```

## The keys (D166, D180; M5 part 2 T4)

These tests check the browser's keys (`ui.md`, "The keys"), written
before their code (M5 part 2, T4), against this shape:

- `Command` is each of the browser's commands that has a key: New row,
  Reopen closed row, Open address, Close row, Show or hide the rows pane,
  Show downloads, Reload, Stop, Back, Forward, Home, Next row and
  Previous row, and T5's Print, Find, Find next and previous, Use
  selection for find, Zoom in, Zoom out and Actual size. `Command::ALL` lists
  them; each has a `name`, read back by `Command::from_name`, the menu
  item's id on the Mac.
- `System` is Linux or the Mac. A key is a `Chord`: a `Key` (a letter
  or the character a key types without Shift, `Key::Char`, or a named
  key) with its modifiers (`Mods`: Ctrl, Shift, Alt or Option, and
  `command`, which is ⌘ on the Mac and Super on Linux).
- `chord(system, command)` is the command's key, D180's on the Mac and
  the browsers' own on Linux (G16), or none where the system's browsers
  have no key for it (T5: Use selection for find on Linux);
  `command(system, chord)` is the command a key is, if any.
- `second_key(system, command)` is a command's second key: on Linux the
  way out of a terminal (G33), Ctrl+Page Down for Next row and
  Ctrl+Page Up for Previous row; on the Mac ⌃Tab and ⌃⇧Tab, beside
  their first keys ⇧⌘] and ⇧⌘[.
- `Command::reserved` says whether a web page may never take the key:
  the set Chrome reserves for itself, of the commands Mako has.
- `route(system, holder, command)` says where the key goes, by what
  holds the keyboard (`Holder`: a web page, a terminal, or one of the
  browser's own views): to the command at once (`Route::Now`), to the
  page first and to the command only if the page doesn't take it
  (`Route::AfterPage`), or to the view and never to the command
  (`Route::Pass`); `routed(system, holder, chord)` says it of a key: its
  command and where it goes: on Linux a second key is the browser's at
  once wherever the keyboard is, and on the Mac the terminal's while one
  holds it.
- `opens_behind(system, button, mods)` says whether a click on a link
  opens it in a new row in the background (D126, D166).
- `menus(system)` is the menus that hold these commands on each system
  (T9a; T4 had the Mac's alone, as `MENUS`), by name, each with its items
  in order (`None` a separator); `Ui::menu_items(system)` is
  each command's item as it is now: its title and whether it is enabled,
  greyed where it doesn't apply to the active viewer (D180).

`k` writes a chord: the key and the modifiers by name.

```rust
fn k(key: Key, mods: &str) -> Chord {
    let has = |m: &str| mods.split('+').any(|x| x == m);
    Chord { key, mods: Mods { ctrl: has("ctrl"), shift: has("shift"), alt: has("alt"), command: has("cmd") } }
}
```

### Each command's key

Each command has the key D180 lists on the Mac, and on Linux the key
Chrome and Firefox give it there (G16): Ctrl for ⌘, Ctrl+Tab for the
next row on both, Escape for Stop and Alt with the arrows for Back and
Forward, Ctrl+J for the downloads as Chrome. T5's are Safari's on the
Mac (⌘P, ⌘F, ⌘G, ⇧⌘G, ⌘E for Use Selection for Find, ⌘= for Zoom In,
⌘- and ⌘0) and Chrome's and Firefox's on Linux (Ctrl+P, Ctrl+F, Ctrl+G,
Ctrl+Shift+G, Ctrl+=, Ctrl+- and Ctrl+0), where Use selection for find
has none. T9's Settings… is ⌘, on the Mac (every Mac app's) and Ctrl+,
on Linux (M5 part 2 T9b's brief). Add to / Remove from Favorites (M6
T16) is ⌘D and Ctrl+D, Safari's, Chrome's and Firefox's. M6 T36's: Show
History ⌘Y (Safari's) and Ctrl+H (Firefox's and Chrome's), Show
Favorites ⌥⌘B (Safari's Show Bookmarks) and Ctrl+B (Firefox's bookmarks
sidebar), Add Lane to Favorites ⇧⌘D and Ctrl+Shift+D (Chrome's and
Firefox's Bookmark All Tabs). Quit (W5 tasks 10 and 11) is ⌘Q, every
Mac app's, and Ctrl+Q, Firefox's and GNOME's apps'. Open File… (D290)
is ⌘O and Ctrl+O. The Develop menu's (D289): Show Web Inspector ⌥⌘I and
Ctrl+Shift+I, Show JavaScript Console ⌥⌘C and Ctrl+Shift+J, Show Page
Source ⌥⌘U and Ctrl+U, Empty Caches ⌥⌘E (none on Linux), Open Terminal
⌥⌘T and Ctrl+Shift+`` ` `` (the key left of 1, by its place); New Document, Disable
Caches and the User Agent's items have none. This fails if any
key is other than these.

```rust
#[test]
fn each_command_has_its_key_on_each_system() {
    use Command::*;
    let c = Key::Char;
    let linux = [
        (NewRow, k(c('t'), "ctrl")),
        (ReopenClosedRow, k(c('t'), "ctrl+shift")),
        (OpenAddress, k(c('l'), "ctrl")),
        (CloseRow, k(c('w'), "ctrl")),
        (ToggleRows, k(c('l'), "ctrl+shift")),
        (ShowDownloads, k(c('j'), "ctrl")),
        (Reload, k(c('r'), "ctrl")),
        (Stop, k(Key::Escape, "")),
        (Back, k(Key::Left, "alt")),
        (Forward, k(Key::Right, "alt")),
        (Home, k(Key::Home, "alt")),
        (NextRow, k(Key::Tab, "ctrl")),
        (PreviousRow, k(Key::Tab, "ctrl+shift")),
        (Print, k(c('p'), "ctrl")),
        (Find, k(c('f'), "ctrl")),
        (FindNext, k(c('g'), "ctrl")),
        (FindPrevious, k(c('g'), "ctrl+shift")),
        (ZoomIn, k(c('='), "ctrl")),
        (ZoomOut, k(c('-'), "ctrl")),
        (ActualSize, k(c('0'), "ctrl")),
        (Settings, k(c(','), "ctrl")),
        (ToggleFavorite, k(c('d'), "ctrl")),
        (ShowHistory, k(c('h'), "ctrl")),
        (ShowFavorites, k(c('b'), "ctrl")),
        (ToggleLaneFavorite, k(c('d'), "ctrl+shift")),
        (TogglePreview, k(c('p'), "ctrl+shift")),
        (SaveAs, k(c('s'), "ctrl")),
        (Quit, k(c('q'), "ctrl")),
        (OpenFile, k(c('o'), "ctrl")),
        (ShowWebInspector, k(c('i'), "ctrl+shift")),
        (ShowJavaScriptConsole, k(c('j'), "ctrl+shift")),
        (ShowPageSource, k(c('u'), "ctrl")),
        (OpenTerminal, k(c('`'), "ctrl+shift")),
    ];
    let mac = [
        (NewRow, k(c('t'), "cmd")),
        (ReopenClosedRow, k(c('t'), "cmd+shift")),
        (OpenAddress, k(c('l'), "cmd")),
        (CloseRow, k(c('w'), "cmd")),
        (ToggleRows, k(c('l'), "cmd+shift")),
        (ShowDownloads, k(c('l'), "cmd+alt")),
        (Reload, k(c('r'), "cmd")),
        (Stop, k(c('.'), "cmd")),
        (Back, k(c('['), "cmd")),
        (Forward, k(c(']'), "cmd")),
        (Home, k(c('h'), "cmd+shift")),
        (NextRow, k(c(']'), "cmd+shift")),
        (PreviousRow, k(c('['), "cmd+shift")),
        (Print, k(c('p'), "cmd")),
        (Find, k(c('f'), "cmd")),
        (FindNext, k(c('g'), "cmd")),
        (FindPrevious, k(c('g'), "cmd+shift")),
        (UseSelectionForFind, k(c('e'), "cmd")),
        (ZoomIn, k(c('='), "cmd")),
        (ZoomOut, k(c('-'), "cmd")),
        (ActualSize, k(c('0'), "cmd")),
        (Settings, k(c(','), "cmd")),
        (ToggleFavorite, k(c('d'), "cmd")),
        (ShowHistory, k(c('y'), "cmd")),
        (ShowFavorites, k(c('b'), "cmd+alt")),
        (ToggleLaneFavorite, k(c('d'), "cmd+shift")),
        (TogglePreview, k(c('p'), "cmd+shift")),
        (SaveAs, k(c('s'), "cmd")),
        (Quit, k(c('q'), "cmd")),
        (OpenFile, k(c('o'), "cmd")),
        (ShowWebInspector, k(c('i'), "cmd+alt")),
        (ShowJavaScriptConsole, k(c('c'), "cmd+alt")),
        (ShowPageSource, k(c('u'), "cmd+alt")),
        (EmptyCaches, k(c('e'), "cmd+alt")),
        (OpenTerminal, k(c('t'), "cmd+alt")),
    ];
    let keyless = 3 + 2 + super::UserAgent::ALL.len();
    assert_eq!(mac.len(), Command::ALL.len() - keyless, "the menus' own two items have no key (T9), nor has Open as Table (W6), New Document, Disable Caches or a User Agent");
    assert_eq!(linux.len(), Command::ALL.len() - keyless - 2, "nor have Use selection for find and Empty Caches on Linux");
    for (system, table) in [(System::Linux, &linux[..]), (System::Mac, &mac[..])] {
        for &(command, key) in table {
            assert_eq!(chord(system, command), Some(key), "{system:?} {command:?}");
        }
    }
    assert_eq!(chord(System::Linux, UseSelectionForFind), None, "no Linux browser has a key for it");
    assert_eq!(chord(System::Linux, EmptyCaches), None, "Chrome has no key for it");
    for system in [System::Linux, System::Mac] {
        assert_eq!(chord(system, ClearBrowsingData), None, "Clear Browsing Data… has none (D180, as Safari)");
        assert_eq!(chord(system, KeyboardShortcuts), None, "nor has Keyboard Shortcuts");
        assert_eq!(chord(system, NewDocument), None, "⌘N and Ctrl+N stay unused, New Window's in browsers (D166)");
        assert_eq!(chord(system, DisableCaches), None);
        for agent in super::UserAgent::ALL {
            assert_eq!(chord(system, UserAgent(agent)), None, "{agent:?}");
        }
    }
    assert_eq!(super::command(System::Linux, k(c('n'), "ctrl")), None, "Ctrl+N is no command");
    assert_eq!(super::command(System::Mac, k(c('n'), "cmd")), None, "nor ⌘N");
}
```

No two commands share a key on one system, a first or a second key
(D166: a key is one command), so the Develop menu's and Open File…'s
keys clash with none, and every command's name is one the menus can
send. This fails if a key is given twice.

```rust
#[test]
fn no_two_commands_share_a_key_on_a_system() {
    for system in [System::Linux, System::Mac] {
        let keys: Vec<(Command, Chord)> = Command::ALL
            .into_iter()
            .flat_map(|c| [chord(system, c), second_key(system, c)].into_iter().flatten().map(move |k| (c, k)))
            .collect();
        for (i, (a, ka)) in keys.iter().enumerate() {
            for (b, kb) in &keys[i + 1..] {
                assert_ne!(ka, kb, "{system:?}: {a:?} and {b:?} share {}", key_label(system, *ka));
            }
        }
        assert!(keys.len() >= 35, "control: {system:?}'s keys were read ({})", keys.len());
    }
}
```

A key is the command it is the key of, and nothing else is a command:
the other system's modifier, an extra modifier, the bare letter, and the
engine's own keys (copy) are none. This fails
if a key is matched loosely (ignoring a modifier), or on the wrong
system's modifier.

```rust
#[test]
fn a_key_is_its_command_and_nothing_else_is_one() {
    for system in [System::Linux, System::Mac] {
        for command in Command::ALL {
            if let Some(key) = chord(system, command) {
                assert_eq!(super::command(system, key), Some(command), "{system:?} {command:?}");
            }
        }
    }
    let c = Key::Char;
    let none = [
        (System::Mac, k(c('t'), "ctrl")),
        (System::Linux, k(c('t'), "cmd")),
        (System::Linux, k(c('t'), "ctrl+alt")),
        (System::Linux, k(c('w'), "ctrl+shift")),
        (System::Linux, k(c('t'), "")),
        (System::Linux, k(c('e'), "ctrl")),
        (System::Linux, k(c('f'), "ctrl+shift")),
        (System::Linux, k(c('p'), "")),
        (System::Linux, k(c('c'), "ctrl")),
        (System::Linux, k(Key::Escape, "shift")),
        (System::Linux, k(Key::Tab, "")),
        (System::Mac, k(Key::Escape, "")),
        (System::Mac, k(Key::Left, "alt")),
        (System::Mac, k(c('w'), "cmd+alt")),
    ];
    for (system, key) in none {
        assert_eq!(super::command(system, key), None, "{system:?} {key:?}");
    }
}
```

Every command has a name of its own, which reads back as that command,
and an unknown name is none. This fails if two commands share a name, a
name doesn't read back, or `ALL` misses one.

```rust
#[test]
fn each_command_has_a_name_of_its_own() {
    let names: HashSet<&str> = Command::ALL.iter().map(|c| c.name()).collect();
    assert_eq!(names.len(), Command::ALL.len());
    for command in Command::ALL {
        assert_eq!(Command::from_name(command.name()), Some(command));
    }
    assert_eq!(Command::from_name("exit"), None);
    assert_eq!(Command::from_name(""), None);
}
```

### The reserved set

A web page may take any key but the ones browsers keep for themselves
(D166). Chrome's list (`IsReservedCommandOrKey`, in Chromium's
`browser_command_controller.cc`) is new tab, close tab, reopen closed
tab, next and previous tab, new window, new private window, close window
and quit; Mako has the first five and quit (it has no windows). Reload, Back, Forward, Stop and the address field aren't
reserved in Chrome, and a page takes them first there. This fails if the
set is wider or narrower than that.

```rust
#[test]
fn the_reserved_keys_are_chromes() {
    use Command::*;
    let reserved: Vec<Command> = Command::ALL.into_iter().filter(|c| c.reserved()).collect();
    assert_eq!(reserved, [Quit, NewRow, ReopenClosedRow, CloseRow, NextRow, PreviousRow]);
}
```

### The way out of a terminal

On Linux Ctrl+Page Down is Next row and Ctrl+Page Up Previous row (G33,
the Human's ruling of 2026-11-24), as in GNOME Terminal and Chrome,
beside Ctrl+Tab and Ctrl+Shift+Tab, which stay. On the Mac ⇧⌘] and ⇧⌘[
are their first keys (the Human's ruling of 2026-11-25: Safari's,
Chrome's and Terminal's for tabs), and ⌃Tab and ⌃⇧Tab, which stay,
their second. No other command has a second key. With Shift, Alt or
Super added, or without Ctrl, Page Up and Page Down are no command
(Ctrl+Shift+Page Down moves a tab in GNOME Terminal and Chrome, which
Mako doesn't), and they are none on the Mac; ⌘] and ⌘[ without Shift
stay Forward and Back there. This fails if the keys are missing, are
other commands, or cross systems.

```rust
#[test]
fn next_and_previous_row_have_two_keys_on_each_system() {
    use Command::*;
    assert_eq!(second_key(System::Linux, NextRow), Some(k(Key::PageDown, "ctrl")));
    assert_eq!(second_key(System::Linux, PreviousRow), Some(k(Key::PageUp, "ctrl")));
    assert_eq!(super::command(System::Linux, k(Key::PageDown, "ctrl")), Some(NextRow));
    assert_eq!(super::command(System::Linux, k(Key::PageUp, "ctrl")), Some(PreviousRow));
    assert_eq!(chord(System::Linux, NextRow), Some(k(Key::Tab, "ctrl")), "Ctrl+Tab stays its first key");
    assert_eq!(chord(System::Linux, PreviousRow), Some(k(Key::Tab, "ctrl+shift")));
    assert_eq!(chord(System::Mac, NextRow), Some(k(Key::Char(']'), "cmd+shift")), "⇧⌘], the menu's key");
    assert_eq!(chord(System::Mac, PreviousRow), Some(k(Key::Char('['), "cmd+shift")));
    assert_eq!(second_key(System::Mac, NextRow), Some(k(Key::Tab, "ctrl")), "⌃Tab stays");
    assert_eq!(second_key(System::Mac, PreviousRow), Some(k(Key::Tab, "ctrl+shift")));
    for (key, mods, want) in [
        (Key::Char(']'), "cmd+shift", NextRow),
        (Key::Char('['), "cmd+shift", PreviousRow),
        (Key::Tab, "ctrl", NextRow),
        (Key::Tab, "ctrl+shift", PreviousRow),
        (Key::Char(']'), "cmd", Forward),
        (Key::Char('['), "cmd", Back),
    ] {
        assert_eq!(super::command(System::Mac, k(key, mods)), Some(want), "Mac {key:?} {mods}");
    }
    for command in Command::ALL {
        if !matches!(command, NextRow | PreviousRow) {
            assert_eq!(second_key(System::Linux, command), None, "{command:?}");
            assert_eq!(second_key(System::Mac, command), None, "{command:?} on the Mac");
        }
    }
    for key in [Key::PageDown, Key::PageUp] {
        for mods in ["", "ctrl+shift", "ctrl+alt", "ctrl+cmd", "alt", "shift"] {
            assert_eq!(super::command(System::Linux, k(key, mods)), None, "{key:?} {mods}");
        }
        assert_eq!(super::command(System::Mac, k(key, "ctrl")), None, "{key:?} on the Mac");
    }
    for key in [Key::Char(']'), Key::Char('[')] {
        assert_eq!(super::command(System::Linux, k(key, "ctrl+shift")), None, "{key:?} is the Mac's alone");
    }
}
```

### Where a key goes

On Linux: with a web page holding the keyboard, a reserved key is the
browser's at once, so the page never sees it and can't take it, and so
are Back, Forward and Home (Alt with an arrow or Home, which WebKitGTK
itself takes from every page that leaves them, so they'd never come
back; found by the `keys` scenario); any other goes to the page first
and is the browser's only if the page doesn't take it. With a terminal holding it, every command's key is the terminal's, the
reserved ones included (Ctrl+W deletes a word, D166); the way out is
the other key, below. With one of the
browser's own views holding it (the bar, the pane, the launcher, an error
page, a dialog), every key is the browser's at once, but Escape, which is
the view's own (it closes the field's edit or a dialog). On the Mac every
command is the menu's, which takes its key before the view (wry's web
view hands every ⌘ key to the menu, `macos.md`, "The menu bar"), a
terminal's included: ⌘ keys are the app's there and Ctrl keys the
terminal's, so Next and Previous row's first keys, ⇧⌘] and ⇧⌘[, leave
it (their second keys, ⌃Tab, are the terminal's: below). This fails if a
page can take a reserved key, the terminal loses one, or the bar loses
Escape.

```rust
#[test]
fn a_key_goes_where_what_holds_the_keyboard_says() {
    use Command::*;
    for command in Command::ALL {
        let linux = |holder| route(System::Linux, holder, command);
        let mac = |holder| route(System::Mac, holder, command);
        let first = command.reserved() || matches!(command, Back | Forward | Home);
        let page = if first { Route::Now } else { Route::AfterPage };
        assert_eq!(linux(Holder::Page), page, "{command:?} in a page");
        assert_eq!(linux(Holder::Terminal), Route::Pass, "{command:?} in a terminal");
        assert_eq!(linux(Holder::Ours), if command == Stop { Route::Pass } else { Route::Now }, "{command:?} in ours");
        assert_eq!(mac(Holder::Page), Route::Now, "{command:?} in a page, Mac");
        assert_eq!(mac(Holder::Ours), Route::Now, "{command:?} in ours, Mac");
        assert_eq!(mac(Holder::Terminal), Route::Now, "{command:?} in a terminal, Mac");
    }
}
```

A key goes where its command's does (`routed` is `route` for a
command's first key), but a second key. On Linux that is the way out,
the browser's at once wherever the keyboard is, a terminal and a web
page included: so Ctrl+Page Down leaves a terminal for the next row
while Ctrl+Tab stays the terminal's, and a page can't take it. On the
Mac it is ⌃Tab, the terminal's while one holds the keyboard, and
elsewhere routed as the first key, ⇧⌘], which leaves the terminal. A
key that is no command is routed nowhere. This fails if the way out is
the terminal's or a page's, the Mac's ⌃Tab is taken from a terminal or
⇧⌘] left to it, or a first key is routed otherwise than its command.

```rust
#[test]
fn a_second_key_goes_where_its_system_says() {
    use Command::*;
    for system in [System::Linux, System::Mac] {
        for holder in [Holder::Page, Holder::Terminal, Holder::Ours] {
            for command in Command::ALL {
                if let Some(key) = chord(system, command) {
                    assert_eq!(routed(system, holder, key), Some((command, route(system, holder, command))), "{system:?} {holder:?} {command:?}");
                }
                if let Some(key) = second_key(system, command) {
                    let want = match (system, holder) {
                        (System::Linux, _) => Route::Now,
                        (System::Mac, Holder::Terminal) => Route::Pass,
                        (System::Mac, _) => route(system, holder, command),
                    };
                    assert_eq!(routed(system, holder, key), Some((command, want)), "{system:?} {holder:?} {command:?}'s second key");
                }
            }
            assert_eq!(routed(system, holder, k(Key::Char('c'), "ctrl")), None);
        }
    }
    assert_eq!(routed(System::Linux, Holder::Terminal, k(Key::PageDown, "ctrl")), Some((NextRow, Route::Now)));
    assert_eq!(routed(System::Linux, Holder::Terminal, k(Key::PageUp, "ctrl")), Some((PreviousRow, Route::Now)));
    assert_eq!(routed(System::Linux, Holder::Terminal, k(Key::Tab, "ctrl")), Some((NextRow, Route::Pass)), "Ctrl+Tab stays the terminal's");
    assert_eq!(routed(System::Mac, Holder::Terminal, k(Key::Char(']'), "cmd+shift")), Some((NextRow, Route::Now)), "⇧⌘] leaves a terminal");
    assert_eq!(routed(System::Mac, Holder::Terminal, k(Key::Char('['), "cmd+shift")), Some((PreviousRow, Route::Now)));
    assert_eq!(routed(System::Mac, Holder::Terminal, k(Key::Tab, "ctrl")), Some((NextRow, Route::Pass)), "⌃Tab stays the terminal's");
    assert_eq!(routed(System::Mac, Holder::Page, k(Key::Tab, "ctrl")), Some((NextRow, Route::Now)), "⌃Tab is the browser's in a page");
}
```

A key coming round is its view's, found among the keys each view was
given (`ui.md`, "Keys in flight"): a page's key comes round to it even
after another view has been given keys since. Once it has, the keys
that view was given before it are dropped (WebKit answers a view's keys
in order, so those were taken), and the view's later keys are kept. A
key never sent, or sent again after it came round, is no one's. A key
with time 0 is never remembered or matched. A view ended takes its keys
with it. A view keeps at most `KEYS_PER_VIEW`, the oldest dropped. This
fails if a key comes round to the wrong view, if a taken key lingers
after a later one came round, if a time of 0 matches, or if an ended
view's key is still found.

```rust
#[test]
fn a_key_coming_round_is_its_views() {
    let key = |time, keyval| KeySeen { release: false, time, keycode: 30, keyval, state: 0 };
    let up = |time, keyval| KeySeen { release: true, ..key(time, keyval) };
    let mut keys = KeysInFlight::default();
    keys.sent("a", key(10, 'x' as u32));
    keys.sent("a", up(11, 'x' as u32));
    keys.sent("a", key(12, '\r' as u32));
    keys.sent("b", key(13, 'y' as u32));
    keys.sent("b", key(14, 'z' as u32));
    assert_eq!(keys.came_round(key(12, '\r' as u32)), Some("a"), "a's Return, after keys given to b");
    assert_eq!(keys.waiting(&"a"), 0, "the x before it, press and release, were taken: dropped");
    assert_eq!(keys.came_round(key(10, 'x' as u32)), None, "a taken key dropped is no one's");
    assert_eq!(keys.came_round(key(13, 'y' as u32)), Some("b"));
    assert_eq!(keys.waiting(&"b"), 1, "b's later key kept");
    assert_eq!(keys.came_round(key(13, 'y' as u32)), None, "once only");
    assert_eq!(keys.came_round(up(14, 'z' as u32)), None, "a release isn't its press");
    assert_eq!(keys.came_round(key(99, 'z' as u32)), None, "never sent");

    keys.sent("a", key(0, 'q' as u32));
    assert_eq!(keys.waiting(&"a"), 0, "time 0 isn't remembered");
    keys.sent("a", key(20, 'q' as u32));
    assert_eq!(keys.came_round(key(0, 'q' as u32)), None, "time 0 never matches");
    assert_eq!(keys.waiting(&"a"), 1);

    keys.ended(&"a");
    assert_eq!(keys.came_round(key(20, 'q' as u32)), None, "an ended view's keys go with it");
    assert_eq!(keys.came_round(key(14, 'z' as u32)), Some("b"), "another view's stay");

    for t in 1..=(KEYS_PER_VIEW as u32 + 1) {
        keys.sent("c", key(t, 'k' as u32));
    }
    assert_eq!(keys.waiting(&"c"), KEYS_PER_VIEW);
    assert_eq!(keys.came_round(key(1, 'k' as u32)), None, "past the cap, the oldest dropped");
    assert_eq!(keys.came_round(key(2, 'k' as u32)), Some("c"));
}
```

### Opening a link behind

A middle click on a link, or a click with Ctrl (Linux) or ⌘ (the Mac),
opens it in a new row in the background (D126, D166), and so does Return
with Ctrl (⌘ on the Mac) on a link that has the keyboard, as in Chrome
(the engine says no button then, `Button::Keyboard`). With Shift as
well, the browsers open it in front instead, which Mako leaves to the
engine for now, so it isn't opened behind; and a plain click, a right
click, and the other system's modifier aren't either (Ctrl-click is the
Mac's right click). This fails if a plain click opens behind, or the
modifier is the wrong system's.

```rust
#[test]
fn a_middle_click_or_a_ctrl_or_cmd_click_opens_behind() {
    let none = Mods::default();
    let with = |m: &str| k(Key::Tab, m).mods;
    let cases = [
        (System::Linux, Button::Middle, none, true),
        (System::Linux, Button::Left, with("ctrl"), true),
        (System::Linux, Button::Left, none, false),
        (System::Linux, Button::Left, with("ctrl+shift"), false),
        (System::Linux, Button::Middle, with("shift"), false),
        (System::Linux, Button::Left, with("cmd"), false),
        (System::Linux, Button::Other, with("ctrl"), false),
        (System::Linux, Button::Keyboard, with("ctrl"), true),
        (System::Linux, Button::Keyboard, none, false),
        (System::Linux, Button::Keyboard, with("ctrl+shift"), false),
        (System::Mac, Button::Keyboard, with("cmd"), true),
        (System::Mac, Button::Keyboard, none, false),
        (System::Mac, Button::Left, with("cmd"), true),
        (System::Mac, Button::Middle, none, true),
        (System::Mac, Button::Left, with("ctrl"), false),
        (System::Mac, Button::Left, none, false),
        (System::Mac, Button::Left, with("cmd+shift"), false),
    ];
    for (system, button, mods, behind) in cases {
        assert_eq!(opens_behind(system, button, mods), behind, "{system:?} {button:?} {mods:?}");
    }
}
```

On macOS a link is opened behind only after a press or key in its view
that could itself open one (`PressSeen`, M5's review R2). Each such
press opens one link behind: two ⌘-clicks whose links the engine
reports only after both presses open both, and a third link a page
makes up after them, with no press between, is refused. A plain click,
a Control click (the Mac's right click) or a ⌘-key that isn't Return
(given as `Button::Other`) sets the count back to none, and so does the
page being replaced (`clear`). A middle press and ⌘-Return each open
one. This fails if a press opens two links, if a second quick press is
lost, or if a press that can't open one, or a new page, leaves earlier
ones standing.

```rust
#[test]
fn a_link_opens_behind_once_per_press_that_could_open_it() {
    let none = Mods::default();
    let with = |m: &str| k(Key::Tab, m).mods;
    let seen = PressSeen::default();
    assert!(!seen.take(), "nothing seen yet");
    seen.saw(System::Mac, Button::Left, with("cmd"));
    assert!(seen.take(), "a ⌘-click");
    assert!(!seen.take(), "a second link with no press between");
    seen.saw(System::Mac, Button::Left, with("cmd"));
    seen.saw(System::Mac, Button::Left, with("cmd"));
    assert!(seen.take(), "the first of two quick ⌘-clicks, reported late");
    assert!(seen.take(), "the second");
    assert!(!seen.take(), "a third link with no press");
    seen.saw(System::Mac, Button::Left, none);
    assert!(!seen.take(), "a plain click");
    seen.saw(System::Mac, Button::Left, with("cmd"));
    seen.saw(System::Mac, Button::Left, with("cmd"));
    seen.saw(System::Mac, Button::Left, with("ctrl"));
    assert!(!seen.take(), "a Control click after ⌘-presses sets them back");
    seen.saw(System::Mac, Button::Left, with("cmd"));
    seen.saw(System::Mac, Button::Other, with("cmd"));
    assert!(!seen.take(), "a ⌘-key that isn't Return sets it back");
    seen.saw(System::Mac, Button::Left, with("cmd"));
    seen.clear();
    assert!(!seen.take(), "a new page sets it back");
    seen.saw(System::Mac, Button::Middle, none);
    assert!(seen.take(), "a middle press");
    seen.saw(System::Mac, Button::Keyboard, with("cmd"));
    assert!(seen.take(), "⌘-Return");
    for _ in 0..10 {
        seen.saw(System::Mac, Button::Left, with("cmd"));
    }
    assert!(seen.take() && seen.take(), "ten ⌘-clicks that opened nothing leave two in hand");
    assert!(!seen.take(), "and no more");
}
```

### The menus (D180; M5 part 2 T9a)

The menus are D180's on each system (`menus`), in the menu bar's order on
the Mac: File (New row, Reopen closed row, Open address, Close row,
Print…), Edit (Find…, Find Next, Find Previous, Use Selection for Find,
after the Mac's own editing items), View (the rows pane, Downloads,
Reload, Stop, Zoom In, Zoom Out, Actual Size), History (Back, Forward,
Home; Show History and Show Favorites, M6 T36; Add to Favorites, M6 T16,
and Add Lane to Favorites, T36; Clear Browsing Data…), Window (Next and
Previous row) and Help (Keyboard Shortcuts); the Mac's Settings… is the
app menu's (`APP_MENU`, T9b). File holds New Document after New row and
Open File… before Open address (D290); Develop (D289), between History
and Window, holds the inspector items, Empty and Disable Caches, the
User Agent's seven, which show as a submenu of their own
(`level_rows`, `nested_menus`), and Open Terminal. Linux's ☰ menu (`BUTTON_MENU`, the ☰
button's) has a submenu for each of those menus, in that order, each
holding the same items with lines between the same groups, but Use
Selection for Find, which has no key there; then its own items,
Settings… and, below a line, Quit (`BUTTON_MENU_ITEMS`, `top_items`; the
Human, 2026-12-05, replacing one menu of sections; W5 task 11). The
Mac's app menu holds Settings… and Mako's own Quit (`APP_MENU`, W5 task
10). The Mac's ☰ button opens no menu
(`MenuButton`). The items of the Mac's own menus (About, Undo to Select
All, Minimize and the rest) aren't the browser's commands, and aren't
here.
This fails if a menu is missing, misplaced or holds an item D180 doesn't
put there.

```rust
#[test]
fn the_menus_are_d180s_on_each_system() {
    use Command::*;
    let flat = |system| -> Vec<(&str, Vec<Command>)> {
        menus(system).iter().map(|(name, items)| (*name, items.iter().flatten().copied().collect())).collect()
    };
    let agents: Vec<Command> = super::UserAgent::ALL.into_iter().map(UserAgent).collect();
    let develop: Vec<Command> = [ShowWebInspector, ShowJavaScriptConsole, ShowPageSource, EmptyCaches, DisableCaches]
        .into_iter()
        .chain(agents.iter().copied())
        .chain([OpenTerminal])
        .collect();
    let file = vec![NewRow, NewDocument, ReopenClosedRow, OpenFile, OpenAddress, CloseRow, SaveAs, Print];
    assert_eq!(
        flat(System::Mac),
        [
            ("File", file.clone()),
            ("Edit", vec![Find, FindNext, FindPrevious, UseSelectionForFind]),
            ("View", vec![ToggleRows, ShowDownloads, Reload, Stop, ZoomIn, ZoomOut, ActualSize, TogglePreview, OpenAsTable]),
            ("History", vec![Back, Forward, Home, ShowHistory, ShowFavorites, ToggleFavorite, ToggleLaneFavorite, ClearBrowsingData]),
            ("Develop", develop.clone()),
            ("Window", vec![NextRow, PreviousRow]),
            ("Help", vec![KeyboardShortcuts]),
        ]
    );
    assert_eq!(
        flat(System::Linux),
        [
            ("File", file),
            ("Edit", vec![Find, FindNext, FindPrevious]),
            ("View", vec![ToggleRows, ShowDownloads, Reload, Stop, ZoomIn, ZoomOut, ActualSize, TogglePreview, OpenAsTable]),
            ("History", vec![Back, Forward, Home, ShowHistory, ShowFavorites, ToggleFavorite, ToggleLaneFavorite, ClearBrowsingData]),
            ("Develop", develop),
            ("Window", vec![NextRow, PreviousRow]),
            ("Help", vec![KeyboardShortcuts]),
        ]
    );
    for system in [System::Linux, System::Mac] {
        let (_, entries) = menus(system).iter().find(|(t, _)| *t == "Develop").copied().expect("Develop");
        let o = |c| Some(MenuRow::Item(c));
        assert_eq!(
            level_rows(entries),
            [
                o(ShowWebInspector),
                o(ShowJavaScriptConsole),
                o(ShowPageSource),
                None,
                o(EmptyCaches),
                o(DisableCaches),
                None,
                Some(MenuRow::Opens(USER_AGENT_MENU)),
                None,
                o(OpenTerminal)
            ],
            "{system:?}: D289's order, the User Agent one row opening its submenu"
        );
        assert_eq!(nested_menus(entries), [(USER_AGENT_MENU, agents.clone())], "{system:?}: its seven, Default first");
        for (title, entries) in menus(system).iter().filter(|(t, _)| *t != "Develop") {
            assert!(nested_menus(entries).is_empty(), "{system:?} {title}: no submenu of its own");
            assert_eq!(level_rows(entries), entries.iter().map(|e| e.map(MenuRow::Item)).collect::<Vec<_>>(), "{system:?} {title}");
        }
        assert!(menus(system).iter().all(|(t, _)| *t != USER_AGENT_MENU), "the submenu's title is no menu's");
    }
    assert_eq!(APP_MENU, [Settings, Quit], "the Mac's Settings… and Quit are the app menu's (D180: Mako, About, Settings…; W5 task 10)");
    assert_eq!(top_items(System::Mac), APP_MENU);
    assert_eq!(BUTTON_MENU_ITEMS, [Some(Settings), None, Some(Quit)], "the ☰ menu's own items, Quit below a line (W5 task 11)");
    assert_eq!(top_items(System::Linux), [Settings, Quit]);
    assert_eq!(menus(System::Linux), BUTTON_MENU, "Linux's menu is the ☰ button's, which the Mac's bar has too");
    let mac_without: Vec<(&str, Vec<Option<Command>>)> = menus(System::Mac)
        .iter()
        .map(|(name, items)| (*name, items.iter().copied().filter(|&i| i != Some(UseSelectionForFind)).collect()))
        .collect();
    let linux: Vec<(&str, Vec<Option<Command>>)> = BUTTON_MENU.iter().map(|(name, items)| (*name, items.to_vec())).collect();
    assert_eq!(linux, mac_without, "each submenu is the Mac's menu, its lines included, but Use Selection for Find");
}
```

Every command with a key has exactly one item (D180), on each system,
in a menu (on Linux, a submenu of the ☰ menu) or among `top_items`;
the only items without a key are the two that open a panel, Clear
Browsing Data… and Keyboard Shortcuts, and Open as Table (W6), which
browsers give no key, and New Document, Disable Caches and the User
Agent's items (and on Linux Empty Caches), which Safari and Chrome give
none. This fails if a command with a
key has no item, or two, or an item without a key creeps in.

```rust
#[test]
fn every_command_with_a_key_has_one_item() {
    use Command::*;
    for system in [System::Linux, System::Mac] {
        let app = top_items(system);
        let items: Vec<Command> =
            menus(system).iter().flat_map(|(_, items)| items.iter().flatten().copied()).chain(app.iter().copied()).collect();
        for command in Command::ALL {
            let n = items.iter().filter(|&&c| c == command).count();
            if chord(system, command).is_some() {
                assert_eq!(n, 1, "{system:?} {command:?}: one item");
            }
        }
        let keyless: Vec<Command> = items.iter().copied().filter(|&c| chord(system, c).is_none()).collect();
        let mut want = vec![NewDocument, OpenAsTable, ClearBrowsingData];
        want.extend((system == System::Linux).then_some(EmptyCaches));
        want.push(DisableCaches);
        want.extend(super::UserAgent::ALL.map(UserAgent));
        want.push(KeyboardShortcuts);
        assert_eq!(keyless, want, "{system:?}");
    }
}
```

A key is written as each system writes it in its menus (`key_label`):
on Linux as GTK's, Firefox's and Chrome's menus do, the modifiers by
name in the order Ctrl, Alt, Shift, Super, joined with `+`, a letter in
upper case, Escape as `Esc`, the arrows as `Left` and `Right`; Zoom In's
`=` as `+`, since Ctrl++ is Zoom In there too (`command`) and Firefox
writes it so. On the Mac as AppKit draws a key equivalent: ⌃⌥⇧⌘ in that
order, then the key, Tab as ⇥. This fails if a key is written otherwise.

```rust
#[test]
fn a_key_is_written_as_each_system_writes_it() {
    use Command::*;
    let label = |system, command| chord(system, command).map(|k| key_label(system, k));
    for (command, want) in [
        (NewRow, "Ctrl+T"),
        (ReopenClosedRow, "Ctrl+Shift+T"),
        (ToggleRows, "Ctrl+Shift+L"),
        (Stop, "Esc"),
        (Back, "Alt+Left"),
        (Forward, "Alt+Right"),
        (Home, "Alt+Home"),
        (NextRow, "Ctrl+Tab"),
        (PreviousRow, "Ctrl+Shift+Tab"),
        (ZoomIn, "Ctrl++"),
        (ZoomOut, "Ctrl+-"),
        (ActualSize, "Ctrl+0"),
        (FindPrevious, "Ctrl+Shift+G"),
        (OpenFile, "Ctrl+O"),
        (ShowWebInspector, "Ctrl+Shift+I"),
        (ShowJavaScriptConsole, "Ctrl+Shift+J"),
        (ShowPageSource, "Ctrl+U"),
        (OpenTerminal, "Ctrl+Shift+`"),
    ] {
        assert_eq!(label(System::Linux, command).as_deref(), Some(want), "Linux {command:?}");
    }
    for (command, want) in [
        (NewRow, "⌘T"),
        (ReopenClosedRow, "⇧⌘T"),
        (ShowDownloads, "⌥⌘L"),
        (Stop, "⌘."),
        (Back, "⌘["),
        (Home, "⇧⌘H"),
        (NextRow, "⇧⌘]"),
        (PreviousRow, "⇧⌘["),
        (ZoomIn, "⌘="),
        (UseSelectionForFind, "⌘E"),
        (OpenFile, "⌘O"),
        (ShowWebInspector, "⌥⌘I"),
        (ShowJavaScriptConsole, "⌥⌘C"),
        (ShowPageSource, "⌥⌘U"),
        (EmptyCaches, "⌥⌘E"),
        (OpenTerminal, "⌥⌘T"),
    ] {
        assert_eq!(label(System::Mac, command).as_deref(), Some(want), "Mac {command:?}");
    }
    assert_eq!(key_label(System::Linux, k(Key::PageDown, "ctrl")), "Ctrl+Page Down", "as GTK writes it");
    assert_eq!(key_label(System::Linux, k(Key::PageUp, "ctrl")), "Ctrl+Page Up");
    assert_eq!(key_label(System::Mac, k(Key::PageDown, "ctrl")), "⌃⇟");
    assert_eq!(key_label(System::Mac, k(Key::Tab, "ctrl+shift")), "⌃⇧⇥", "the Mac's second key, as AppKit writes it");
    let super_t = Chord { key: Key::Char('t'), mods: Mods { ctrl: true, shift: true, alt: true, command: true } };
    assert_eq!(key_label(System::Linux, super_t), "Ctrl+Alt+Shift+Super+T");
    assert_eq!(key_label(System::Mac, super_t), "⌃⌥⇧⌘T");
}
```

### The keyboard shortcuts (D180; M5 part 2 T9a)

The Keyboard Shortcuts window lists Mako's keys per viewer, from the
bindings themselves (`shortcuts`, from `chord`, `second_key` and `routed`:
no second list to drift), each command with every key of it that
reaches the browser there, joined by "or", and the shell's common keys,
marked as the shell's:

- web pages and PDFs: every command with a key, in `Command::ALL`'s
  order, with its second key too where it has one (Next row is Ctrl+Tab
  or Ctrl+Page Down on Linux, ⇧⌘] or ⌃⇥ on the Mac), each marked where a page may use the key
  first (`page_first`, `Route::AfterPage`);
- the launcher: the keys that reach the browser there (Settings… and
  Quit first, in `Command::ALL`'s order), but those that act
  on a web page only (Reload, Stop, Back, Forward, Print, find and zoom);
  Home among them, which opens home there while home is an address;
- a terminal: the keys that reach the browser while it is active, which on
  Linux is the way out alone, Ctrl+Page Down and Ctrl+Page Up (every
  other key is the terminal's, D166, G33: Ctrl+Q included), and on the Mac all but those
  acting on a web page, Next and Previous row by ⇧⌘] and ⇧⌘[ alone
  (⌃Tab is the terminal's there);
- the shell's: Ctrl+C, Ctrl+D, Ctrl+Z, Ctrl+L, Ctrl+R and Tab at least,
  written as the system writes keys;
- the Develop menu's keys only while Show Develop menu is on (D289):
  with it off no viewer lists one, and with it on each is listed where
  the others of its kind are (the inspector items in a page only).

This fails if a bound key is missing from the page's list or written
otherwise, a key is listed where it doesn't reach the browser, a
Develop key is listed while the menu is off, or the shell's keys are
missing.

```rust
#[test]
fn the_shortcuts_list_every_key_from_the_bindings() {
    use Command::*;
    for (system, develop) in [(System::Linux, false), (System::Mac, false), (System::Linux, true), (System::Mac, true)] {
        let s = shortcuts(system, develop);
        let viewers: Vec<&str> = s.viewers.iter().map(|g| g.viewer).collect();
        assert_eq!(viewers, ["page", "launcher", "terminal"], "{system:?}");
        let label = |c| {
            let keys: Vec<String> = [chord(system, c), second_key(system, c)].into_iter().flatten().map(|k| key_label(system, k)).collect();
            (!keys.is_empty()).then(|| keys.join(" or "))
        };
        let want: Vec<(Command, String)> =
            Command::ALL.into_iter().filter(|c| develop || !c.develop()).filter_map(|c| label(c).map(|k| (c, k))).collect();
        let got: Vec<(Command, String)> = s.viewers[0].keys.iter().map(|k| (k.command, k.key.clone())).collect();
        assert_eq!(got, want, "{system:?}: every bound key, in a page");
        let listed = |c: Command| s.viewers.iter().any(|g| g.keys.iter().any(|k| k.command == c));
        for c in Command::ALL.into_iter().filter(|c| c.develop() && chord(system, *c).is_some()) {
            assert_eq!(listed(c), develop, "{system:?} {c:?}: listed only while the Develop menu is on");
        }
        for k in &s.viewers[0].keys {
            assert_eq!(k.page_first, route(system, Holder::Page, k.command) == Route::AfterPage, "{system:?} {:?}", k.command);
            assert!(!k.title.is_empty());
        }
        let launcher: Vec<Command> = s.viewers[1].keys.iter().map(|k| k.command).collect();
        let mut ours = vec![Settings, Quit, NewRow, ReopenClosedRow, OpenFile, OpenAddress, CloseRow, ToggleRows, ShowDownloads, Home, ShowHistory, ShowFavorites];
        if develop {
            ours.extend((system == System::Mac).then_some(EmptyCaches));
            ours.push(OpenTerminal);
        }
        ours.extend([NextRow, PreviousRow]);
        assert_eq!(launcher, ours, "{system:?}, Develop {develop}");
        let terminal: Vec<Command> = s.viewers[2].keys.iter().map(|k| k.command).collect();
        match system {
            System::Linux => {
                assert_eq!(terminal, [NextRow, PreviousRow], "every other key is the terminal's (D166, G33)");
                let keys: Vec<&str> = s.viewers[2].keys.iter().map(|k| k.key.as_str()).collect();
                assert_eq!(keys, ["Ctrl+Page Down", "Ctrl+Page Up"], "the way out alone, not Ctrl+Tab");
                assert!(s.viewers[2].note.contains("Ctrl+Page Down"), "{}", s.viewers[2].note);
                let page = s.viewers[0].keys.iter().find(|k| k.command == NextRow).map(|k| k.key.as_str());
                assert_eq!(page, Some("Ctrl+Tab or Ctrl+Page Down"));
            }
            System::Mac => {
                assert_eq!(terminal, ours, "Develop {develop}");
                let rows: Vec<&str> = s.viewers[2].keys.iter().filter(|k| matches!(k.command, NextRow | PreviousRow)).map(|k| k.key.as_str()).collect();
                assert_eq!(rows, ["⇧⌘]", "⇧⌘["], "⇧⌘] leaves a terminal, ⌃Tab doesn't");
                assert!(s.viewers[2].note.contains("⇧⌘]"), "{}", s.viewers[2].note);
                let page: Vec<&str> = s.viewers[0].keys.iter().filter(|k| matches!(k.command, NextRow | PreviousRow)).map(|k| k.key.as_str()).collect();
                assert_eq!(page, ["⇧⌘] or ⌃⇥", "⇧⌘[ or ⌃⇧⇥"], "both keys, in a page");
            }
        }
        let ctrl = |c: char| key_label(system, Chord { key: Key::Char(c), mods: Mods { ctrl: true, ..Mods::default() } });
        let shell: Vec<&str> = s.shell.iter().map(|k| k.key.as_str()).collect();
        for c in ['c', 'd', 'z', 'l', 'r'] {
            assert!(shell.contains(&ctrl(c).as_str()), "{system:?}: the shell's {} in {shell:?}", ctrl(c));
        }
        let tab = key_label(system, Chord { key: Key::Tab, mods: Mods::default() });
        assert!(shell.contains(&tab.as_str()), "{system:?}: Tab");
        assert!(s.shell.iter().all(|k| !k.what.is_empty()));
    }
}
```

One rule says which commands can act on each kind of viewer at all
(`Command::acts_on`), and both the menus' greying and the Keyboard
Shortcuts window's lists come from it (T9a's review, round 1: the
shortcuts had filters of their own): a command that can't act on the
launcher or a terminal is greyed while it is active, whatever else holds
(Add to Favorites, M6 T16, and Add Lane to Favorites, T36, act on a web
page only),
and a viewer's shortcuts are exactly the commands with a key that reaches
the browser there (`routed`) and that can act on it. On the launcher,
not what acts on a web page only (Home can: with an address as home it
opens it there, `can_go_home`); on a terminal, nothing
acting on a web page only, on both systems (on the Mac Next and Previous
row act on a terminal by ⇧⌘] and ⇧⌘[). This fails if the two drift
apart, or the rule changes.

```rust
#[test]
fn the_greying_and_the_shortcuts_follow_one_rule() {
    use Command::*;
    let web = [
        Reload, Stop, Back, Forward, Print, Find, FindNext, FindPrevious, UseSelectionForFind, ZoomIn, ZoomOut, ActualSize, ToggleFavorite,
        ToggleLaneFavorite, TogglePreview, SaveAs, OpenAsTable, ShowWebInspector, ShowJavaScriptConsole, ShowPageSource,
    ];
    for system in [System::Linux, System::Mac] {
        for c in Command::ALL {
            assert!(c.acts_on(Viewer::Page), "{system:?} {c:?}: everything can act on a web page");
            assert_eq!(c.acts_on(Viewer::Launcher), !web.contains(&c), "{system:?} {c:?} on the launcher");
            assert_eq!(c.acts_on(Viewer::Terminal), !web.contains(&c), "{system:?} {c:?} on a terminal");
        }
        let s = shortcuts(system, true);
        for (group, viewer, holder) in [(1, Viewer::Launcher, Holder::Ours), (2, Viewer::Terminal, Holder::Terminal)] {
            let got: Vec<Command> = s.viewers[group].keys.iter().map(|k| k.command).collect();
            let want: Vec<Command> = Command::ALL
                .into_iter()
                .filter(|&c| {
                    let reaches = [chord(system, c), second_key(system, c)]
                        .into_iter()
                        .flatten()
                        .any(|k| routed(system, holder, k).is_some_and(|(_, r)| r != Route::Pass));
                    reaches && c.acts_on(viewer)
                })
                .collect();
            assert_eq!(got, want, "{system:?} {viewer:?}");
        }
        let mut ui = sample_ui();
        assert!(ui.rows.select("r1"));
        ui.bar(BarPage { folder: "~".into(), ..BarPage::default() }, false, false);
        for item in ui.menu_items(system) {
            if !item.command.acts_on(Viewer::Terminal) {
                assert!(!item.enabled, "{system:?} {:?} greyed on a terminal", item.command);
            }
        }
        ui.rows.new_launcher();
        ui.bar(BarPage::default(), false, false);
        for item in ui.menu_items(system) {
            if !item.command.acts_on(Viewer::Launcher) {
                assert!(!item.enabled, "{system:?} {:?} greyed on the launcher", item.command);
            }
        }
    }
}
```

Open as Table (W6) applies only to a web page whose address is a local
JSON file's; once the page is marked for the grid (`open_as_table`, only
on a page not there already) the item is Open as Text. The mark holds
while the page's address is that one, takes no other page or kind, and
is taken off by `not_as_table` or by the page going elsewhere. Nothing
of it is in the saved navigator. This fails if the item applies to a CSV
(which opens in the grid by itself), a web address or a launcher, or if
the mark outlives the address.

```rust
#[test]
fn open_as_table_applies_to_a_local_json_page_and_marks_it_for_this_run() {
    let enabled = |ui: &Ui| {
        ui.menu_items(System::Linux).into_iter().find(|i| i.command == Command::OpenAsTable).is_some_and(|i| i.enabled)
    };
    let mut ui = sample_ui();
    let json = "file:///tmp/data.json";
    let id = ui.rows.typed(json);
    ui.bar(BarPage { url: json.into(), ..BarPage::default() }, false, false);
    assert!(enabled(&ui), "a local JSON page shown as text");
    assert!(ui.menu_applies(System::Linux, Command::OpenAsTable) && ui.menu_applies(System::Mac, Command::OpenAsTable));
    let saved = ui.rows.to_toml();
    assert!(ui.open_as_table(&id));
    assert!(ui.shows_as_table(ui.rows.page(&id).unwrap()));
    let item = ui.menu_items(System::Linux).into_iter().find(|i| i.command == Command::OpenAsTable).unwrap();
    assert!(item.enabled && item.title == "Open as Text", "in the grid, the item is Open as Text: {item:?}");
    assert!(!ui.open_as_table(&id), "marked once");
    assert_eq!(ui.rows.to_toml(), saved, "nothing of the mark is saved");
    assert!(ui.rows.set_url(&id, "file:///tmp/other.json"));
    assert!(!ui.shows_as_table(ui.rows.page(&id).unwrap()), "the mark holds only for its address");
    assert!(ui.open_as_table(&id));
    ui.not_as_table(&id);
    assert!(!ui.shows_as_table(ui.rows.page(&id).unwrap()), "taken off");
    for url in ["file:///tmp/data.csv", "https://example.com/data.json", "file:///tmp/notes.md"] {
        assert!(ui.rows.set_url(&id, url));
        ui.bar(BarPage { url: url.into(), ..BarPage::default() }, false, false);
        assert!(!enabled(&ui), "{url}");
        assert!(!ui.open_as_table(&id), "{url}");
    }
    let launcher = ui.rows.new_launcher();
    ui.bar(BarPage::default(), false, false);
    assert!(!enabled(&ui) && !ui.open_as_table(&launcher), "a launcher");
    assert!(!ui.open_as_table("nobody"));
}
```

A JSON page is guessed first and switches either way (W7, the Human,
2026-12-19): an unmarked JSON page is guessed in the grid, once; the
reader's "not a list" turns only a guess into text, never a table the
user asked for; shown as text it is never guessed again, and the item is
Open as Table; Open as Text acts only on a page in the grid, and drops a
chosen key. Nothing of it is saved, and a typed address (`not_as_table`)
is guessed again. A CSV, a web address or no page is never guessed nor
switched.

```rust
#[test]
fn a_json_page_is_guessed_first_and_switches_either_way_for_this_run() {
    let item = |ui: &Ui| ui.menu_items(System::Mac).into_iter().find(|i| i.command == Command::OpenAsTable).unwrap();
    let mut ui = sample_ui();
    let json = "file:///tmp/rows.json";
    let id = ui.rows.typed(json);
    ui.bar(BarPage { url: json.into(), ..BarPage::default() }, false, false);
    let saved = ui.rows.to_toml();
    assert!(ui.guess_table(&id), "an unmarked JSON page is guessed in the grid");
    assert!(ui.guesses(&id) && ui.shows_as_table(ui.rows.page(&id).unwrap()));
    assert!(!ui.guess_table(&id), "guessed once");
    assert_eq!((item(&ui).enabled, item(&ui).title), (true, "Open as Text"));
    assert!(ui.guessed_text(&id), "the reader said it isn't a list of records");
    assert!(!ui.guesses(&id) && !ui.shows_as_table(ui.rows.page(&id).unwrap()));
    assert!(!ui.guessed_text(&id) && !ui.guess_table(&id), "a page shown as text isn't guessed again");
    assert_eq!((item(&ui).enabled, item(&ui).title), (true, "Open as Table"));
    assert!(ui.open_as_table(&id) && !ui.guesses(&id), "asked for, not guessed");
    assert!(!ui.guessed_text(&id), "a table the user asked for stays one");
    assert!(ui.open_as_text(&id), "Open as Text from the grid");
    assert!(!ui.open_as_text(&id), "shown as text already");
    assert!(ui.open_as_table(&id) && ui.open_key_as_table(&id, "data") && ui.open_as_text(&id));
    assert_eq!(ui.table_key(&id), None, "Open as Text drops the key");
    assert_eq!(ui.rows.to_toml(), saved, "nothing of the choice is saved");
    ui.not_as_table(&id);
    assert!(ui.guess_table(&id), "a typed address is guessed again");
    for url in ["file:///tmp/data.csv", "https://example.com/data.json"] {
        assert!(ui.rows.set_url(&id, url));
        assert!(!ui.guess_table(&id) && !ui.open_as_text(&id), "{url}");
    }
    assert!(!ui.guess_table("nobody") && !ui.open_as_text("nobody"));
}
```

A key opened from the grid's page (Open "key" as a table) is kept with
the mark (`open_key_as_table`), only on a page marked for the grid, and
only while its address is the one marked; Open as Table again doesn't
take it off, and `not_as_table` (an address typed) does, with the mark.
Nothing of it is saved.

```rust
#[test]
fn a_key_opened_as_the_table_is_kept_with_the_mark_for_this_run() {
    let mut ui = sample_ui();
    let json = "file:///tmp/api.json";
    let id = ui.rows.typed(json);
    let saved = ui.rows.to_toml();
    assert!(!ui.open_key_as_table(&id, "data"), "not marked for the grid");
    assert!(ui.open_as_table(&id));
    assert_eq!(ui.table_key(&id), None);
    assert!(ui.open_key_as_table(&id, "data"));
    assert_eq!(ui.table_key(&id).as_deref(), Some("data"));
    assert!(ui.shows_as_table(ui.rows.page(&id).unwrap()));
    assert!(!ui.open_as_table(&id), "marked already: the key stays");
    assert_eq!(ui.table_key(&id).as_deref(), Some("data"));
    assert_eq!(ui.rows.to_toml(), saved, "nothing of the key is saved");
    assert!(ui.rows.set_url(&id, "file:///tmp/other.json"));
    assert_eq!(ui.table_key(&id), None, "the key holds only for its address");
    assert!(!ui.open_key_as_table(&id, "data"));
    assert!(ui.rows.set_url(&id, json));
    ui.not_as_table(&id);
    assert_eq!(ui.table_key(&id), None);
    assert!(!ui.shows_as_table(ui.rows.page(&id).unwrap()), "Open as text takes the mark off");
    assert_eq!(ui.table_key("nobody"), None);
}
```

A menu item runs only if it is in this system's menus and applies now
(`Ui::menu_applies`, which main asks before it acts on the popup's
`command`): a greyed item doesn't, nor does a command the system's menus
don't hold, such as Use Selection for Find from Linux's ☰ menu, even on
a web page, where the Mac's menu bar runs it. The Mac has no ☰ menu
(`MenuButton`), so a ☰ item that its menu bar doesn't hold doesn't run
there. This fails if a message can run what the menu greys or doesn't
show.

```rust
#[test]
fn a_menu_item_runs_only_where_the_menu_shows_it_enabled() {
    use Command::*;
    let mut ui = sample_ui();
    assert!(!ui.menu_applies(System::Linux, Reload), "nothing shown: Reload is greyed");
    assert!(ui.menu_applies(System::Linux, NewRow));
    assert!(ui.rows.select("r4"));
    ui.bar(BarPage { url: "https://p2.example/".into(), ..BarPage::default() }, false, false);
    assert!(ui.menu_applies(System::Linux, Reload), "a web page: Reload applies");
    assert!(!ui.menu_applies(System::Linux, UseSelectionForFind), "not in Linux's menu, so never from it");
    assert!(ui.menu_applies(System::Mac, UseSelectionForFind), "the Mac's Edit menu holds it");
    assert!(ui.menu_applies(System::Mac, Settings), "the Mac's app menu holds Settings…");
    assert!(ui.menu_applies(System::Linux, Settings), "Linux's ☰ menu holds it");
    let mac = |c: Command| APP_MENU.contains(&c) || menus(System::Mac).iter().any(|(_, items)| items.contains(&Some(c)));
    for command in Command::ALL {
        if !mac(command) {
            assert!(!ui.menu_applies(System::Mac, command), "not in the Mac's menu bar, so never from a ☰ menu there: {command:?}");
        }
    }
}
```

### The Develop menu (D289, D220)

The Develop menu's items are for no kind of viewer while Show Develop
menu is off: on both systems none is for the kind or enabled, so the ☰
menu has no Develop submenu and none of them runs (`menu_applies`, which
main asks before it acts on one). With it on, the three inspector items
are for a web page only (D220), so on the launcher, a terminal, a
Markdown page, a table file's grid, a JSON page in the grid and an error
page they are greyed on the Mac and left out of the ☰ menu, and so are
the User Agent's seven, whose ☰ submenu is then left out with them, and
whose mark there is Default's whatever the page chose; Empty and Disable
Caches and Open Terminal are for every kind and apply. New Document and Open File… always apply, the setting
either way. Disable Caches and the User Agent's items carry a mark,
Default the one checked; no other item has one. This fails if a Develop
item shows or runs while the menu is off, an inspector item applies to
one of Mako's own views, or a mark is missing or misplaced.

```rust
#[test]
fn the_develop_menus_items_follow_the_setting_and_the_viewer() {
    use Command::*;
    let develop: Vec<Command> = Command::ALL.into_iter().filter(|c| c.develop()).collect();
    assert_eq!(develop.len(), 6 + super::UserAgent::ALL.len(), "control: {develop:?}");
    let inspect = [ShowWebInspector, ShowJavaScriptConsole, ShowPageSource];
    let state = |ui: &Ui, system: System, c: Command| {
        let i = items(ui, system).remove(&c).expect("an item");
        (i.kind, i.enabled)
    };
    let develop_shown = |ui: &Ui| ui.button_menu(System::Linux).0.iter().any(|s| s.title == "Develop");
    let mut ui = sample_ui();
    assert!(ui.rows.select("r4"));
    ui.bar(BarPage { url: "https://p2.example/".into(), ..BarPage::default() }, false, false);
    for system in [System::Linux, System::Mac] {
        for &c in &develop {
            assert_eq!(state(&ui, system, c), (false, false), "{system:?} {c:?}: off, in no menu");
            assert!(!ui.menu_applies(system, c), "{system:?} {c:?}: off, it doesn't run");
        }
        for c in [NewDocument, OpenFile] {
            assert_eq!(state(&ui, system, c), (true, true), "{system:?} {c:?}: always");
        }
    }
    assert!(!develop_shown(&ui), "off: no Develop submenu in the ☰ menu");

    ui.set_settings(super::Settings { develop: true, ..ui.settings.clone() });
    for system in [System::Linux, System::Mac] {
        for &c in &develop {
            assert_eq!(state(&ui, system, c), (true, true), "{system:?} {c:?}: on, on a web page");
            assert!(ui.menu_applies(system, c), "{system:?} {c:?}");
        }
    }
    assert!(ui.open_popup(Popup::Menu));
    let (subs, _) = ui.button_menu(System::Linux);
    let dev = subs.iter().find(|s| s.title == "Develop").expect("on: Develop shown");
    let rows: Vec<Vec<&str>> = dev.groups.iter().map(|g| g.iter().map(|e| e.submenu.unwrap_or(e.command)).collect()).collect();
    assert_eq!(
        rows,
        [
            vec!["show-web-inspector", "show-javascript-console", "show-page-source"],
            vec!["empty-caches", "disable-caches"],
            vec![USER_AGENT_MENU],
            vec!["open-terminal"]
        ]
    );
    let agents = subs.iter().find(|s| s.title == USER_AGENT_MENU).expect("its User Agent submenu");
    assert_eq!(agents.parent, Some("Develop"));
    let marks: Vec<(&str, Option<bool>)> = agents.groups.concat().iter().map(|e| (e.title, e.checked)).collect();
    assert_eq!(
        marks,
        [
            ("Default", Some(true)),
            ("Safari for Mac", Some(false)),
            ("Safari for iPhone", Some(false)),
            ("Safari for iPad", Some(false)),
            ("Chrome", Some(false)),
            ("Edge", Some(false)),
            ("Firefox", Some(false))
        ]
    );
    for system in [System::Linux, System::Mac] {
        for i in ui.menu_items(system) {
            let want = match i.command {
                DisableCaches => Some(false),
                UserAgent(a) => Some(a == super::UserAgent::Default),
                _ => None,
            };
            assert_eq!(i.checked, want, "{system:?} {:?}'s mark", i.command);
        }
    }
    ui.caches_off = true;
    for system in [System::Linux, System::Mac] {
        let mark = ui.menu_items(system).into_iter().find(|i| i.command == DisableCaches).and_then(|i| i.checked);
        assert_eq!(mark, Some(true), "{system:?}: Disable Caches' mark is the state's");
    }
    ui.caches_off = false;
    ui.caches_available = false;
    for system in [System::Linux, System::Mac] {
        let item = ui.menu_items(system).into_iter().find(|i| i.command == DisableCaches).expect("the item");
        assert!(item.kind && !item.enabled && item.checked == Some(false), "{system:?}: where the platform can't, it is greyed, unchecked");
        assert!(!ui.menu_applies(system, DisableCaches), "{system:?}: and it doesn't run");
    }
    ui.caches_available = true;
    let page = ui.rows.focused_page().map(|p| p.id.clone()).expect("a web page focused");
    ui.agents.insert(page.clone(), super::UserAgent::Edge);
    ui.agents.insert("e999".into(), super::UserAgent::Firefox);
    for system in [System::Linux, System::Mac] {
        let marked: Vec<Command> = ui.menu_items(system).into_iter().filter(|i| i.checked == Some(true)).map(|i| i.command).collect();
        assert_eq!(marked, [UserAgent(super::UserAgent::Edge)], "{system:?}: the active page's agent is the one checked");
    }
    ui.agents.clear();
    assert!(ui.open_submenu(Some(USER_AGENT_MENU)), "the User Agent opens as a level of its own");
    assert_eq!(ui.menu_height(), menu_box_height(1 + 7, 0));
    assert!(ui.open_submenu(Some("Develop")) && ui.menu_height() == menu_box_height(1 + 3 + 2 + 1 + 1, 3), "back in Develop");
    ui.close_popup();

    // Mako's own views: the inspector items are for a web page only.
    let terminal = |ui: &mut Ui| {
        assert!(ui.rows.select("r1"));
        ui.bar(BarPage { folder: "~".into(), ..BarPage::default() }, false, false);
    };
    let launcher = |ui: &mut Ui| {
        ui.rows.new_launcher();
        ui.bar(BarPage::default(), false, false);
    };
    let markdown = |ui: &mut Ui| {
        ui.rows.typed("file:///n/a.md");
        ui.bar(BarPage { url: "file:///n/a.md".into(), markdown: true, markdown_mode: Some(Mode::Preview), ..BarPage::default() }, false, false);
    };
    let csv = |ui: &mut Ui| {
        ui.rows.typed("file:///tmp/data.csv");
        ui.bar(BarPage { url: "file:///tmp/data.csv".into(), ..BarPage::default() }, false, false);
    };
    let json_grid = |ui: &mut Ui| {
        let id = ui.rows.typed("file:///tmp/rows.json");
        assert!(ui.open_as_table(&id));
        ui.bar(BarPage { url: "file:///tmp/rows.json".into(), ..BarPage::default() }, false, false);
    };
    let error = |ui: &mut Ui| {
        assert!(ui.rows.select("r4"));
        ui.bar(BarPage { url: "https://p2.example/".into(), refused: true, ..BarPage::default() }, false, false);
    };
    type Show<'a> = &'a dyn Fn(&mut Ui);
    let views: [(&str, Show); 6] =
        [("a terminal", &terminal), ("the launcher", &launcher), ("a Markdown page", &markdown), ("a CSV's grid", &csv), ("a JSON grid", &json_grid), ("an error page", &error)];
    for (what, show) in views {
        for on in [false, true] {
            let mut ui = sample_ui();
            ui.set_settings(super::Settings { develop: on, ..ui.settings.clone() });
            show(&mut ui);
            if let Some(id) = ui.rows.focused_page().map(|p| p.id.clone()) {
                ui.agents.insert(id, super::UserAgent::Chrome);
            }
            for system in [System::Linux, System::Mac] {
                let marked: Vec<Command> =
                    ui.menu_items(system).into_iter().filter(|i| i.checked == Some(true) && matches!(i.command, UserAgent(_))).map(|i| i.command).collect();
                assert_eq!(marked, [UserAgent(super::UserAgent::Default)], "{what}: a page's old agent isn't shown off a web page");
            }
            for system in [System::Linux, System::Mac] {
                for &c in &develop {
                    let want = on && !c.for_web_pages();
                    assert_eq!(state(&ui, system, c), (want, want), "{what}, Develop {on}, {system:?}: {c:?}");
                    assert_eq!(c.for_web_pages(), inspect.contains(&c) || matches!(c, UserAgent(_)), "{c:?}");
                }
            }
            let (subs, _) = ui.button_menu(System::Linux);
            let shown: Vec<&str> = subs.iter().filter(|s| s.title == "Develop").flat_map(|s| s.groups.concat()).map(|e| e.submenu.unwrap_or(e.command)).collect();
            let want: Vec<&str> = if on { vec!["empty-caches", "disable-caches", "open-terminal"] } else { vec![] };
            assert_eq!(shown, want, "{what}, Develop {on}: the ☰ menu's Develop");
        }
    }
    let mut ui = sample_ui();
    ui.set_settings(super::Settings { develop: true, ..ui.settings.clone() });
    let id = ui.rows.typed("file:///tmp/rows.json");
    ui.bar(BarPage { url: "file:///tmp/rows.json".into(), ..BarPage::default() }, false, false);
    assert!(!ui.shows_as_table(ui.rows.page(&id).unwrap()) && ui.menu_applies(System::Linux, ShowPageSource), "a JSON page as text is a web page");
}
```

The Develop menu's keys and Open File…'s go where any command's key
goes (`routed`; D166): on Linux to a web page first (none is reserved:
Ctrl+Shift+I, Ctrl+Shift+J, Ctrl+U, Ctrl+O and Ctrl+Shift+` are a
page's first, as in Chrome), to a terminal and never the browser, and
at once from one of the browser's own views; on the Mac the menu's at
once, a terminal's included. Open Terminal on Linux is the key left of
1 with Ctrl+Shift, by its place (`linux.md`, `chord_of` reads it as
`` ` `` whatever the layout types), written "Ctrl+Shift+`"; what a US
layout types there with Shift, `~`, is no command, nor is the key
without Shift. This fails if a new key is reserved or routed otherwise
than its kind, or Open Terminal is matched by a layout's character.

```rust
#[test]
fn the_new_keys_route_as_every_commands_do() {
    use Command::*;
    let new = [OpenFile, ShowWebInspector, ShowJavaScriptConsole, ShowPageSource, EmptyCaches, OpenTerminal];
    for c in new {
        assert!(!c.reserved(), "{c:?}");
        for system in [System::Linux, System::Mac] {
            let Some(key) = chord(system, c) else { continue };
            for (holder, linux) in [(Holder::Page, Route::AfterPage), (Holder::Terminal, Route::Pass), (Holder::Ours, Route::Now)] {
                let want = if system == System::Linux { linux } else { Route::Now };
                assert_eq!(routed(system, holder, key), Some((c, want)), "{system:?} {holder:?} {c:?}");
            }
        }
    }
    assert_eq!(super::command(System::Linux, k(Key::Char('`'), "ctrl+shift")), Some(OpenTerminal), "the key left of 1, by its place");
    assert_eq!(key_label(System::Linux, k(Key::Char('`'), "ctrl+shift")), "Ctrl+Shift+`");
    assert_eq!(super::command(System::Linux, k(Key::Char('~'), "ctrl+shift")), None, "what a layout types there is no command");
    assert_eq!(super::command(System::Linux, k(Key::Char('`'), "ctrl")), None, "Shift is part of it");
    assert_eq!(super::command(System::Mac, k(Key::Char('i'), "cmd")), None, "⌘I alone is no command");
    assert_eq!(super::command(System::Mac, k(Key::Char('e'), "cmd")), Some(UseSelectionForFind), "⌘E stays; ⌥⌘E is Empty Caches");
}
```

### The ☰ menu and the panels (D180; M5 part 2 T9a)

The ☰ menu, Clear Browsing Data… and Keyboard Shortcuts show in one view
of the browser's own (`Popup`), one of them at a time: opening one
closes the other (`Ui::open_popup`, which says whether anything
changed), and `Ui::close_panels` closes whichever is open and says
whether one was. The right pane is no panel: it stays open through
both. This fails if two can be open at once, a close misreports a
change, or the right pane closes with the panels.

```rust
#[test]
fn one_panel_is_open_at_a_time() {
    let mut ui = sample_ui();
    assert_eq!(ui.popup(), None);
    assert!(ui.open_popup(Popup::Menu));
    assert_eq!(ui.popup(), Some(Popup::Menu));
    assert!(!ui.open_popup(Popup::Menu), "open already: no change");
    assert!(ui.open_popup(Popup::ClearData), "an item of the menu opens its panel in the menu's place");
    assert_eq!(ui.popup(), Some(Popup::ClearData));
    assert!(ui.close_panels());
    assert_eq!(ui.popup(), None);
    assert!(!ui.close_panels(), "nothing open: no change");
    assert_eq!(ui.close_popup(), None);
    assert!(ui.open_right(RightTab::Downloads));
    assert!(ui.open_popup(Popup::Shortcuts));
    assert!(ui.right_open(), "the right pane is no panel: it stays");
    assert_eq!(ui.close_popup(), Some(Popup::Shortcuts));
    assert!(ui.open_popup(Popup::Menu) && ui.close_panels());
    assert!(ui.right_open(), "nor does closing the panels close it");
}
```

Where each goes (`popup_panel`, `Ui::popup_place`): the ☰ button is the
one before the bell, the bar's last control, on both systems (D180; on
the Mac too, the Human, 2026-11-24, where it opens the settings, not
this menu), so Linux's menu drops from it, `MENU_WIDTH` wide, its right
edge a button (`BUTTON_STEP`) and `BAR_INSET` from the window's, its top
the bar's bottom, as tall as the level it shows (`Ui::menu_height`). The
popups' places are the same on both systems. Clear Browsing Data… and
Keyboard Shortcuts are panels over the page, centred across the window
and `PANEL_GAP` below the bar, as a Mac sheet drops from a window's top:
Clear `CLEAR_WIDTH` by `CLEAR_HEIGHT`, Shortcuts `SHORTCUTS_WIDTH` wide
(less at a narrow window, keeping `PANEL_GAP` each side) and as tall as
fits, to `SHORTCUTS_HEIGHT`, scrolling inside. All fit at the minimum
size. The layout gives the open one's place (`Arrangement::popup`), and
nothing else moves. This fails if a panel is placed anywhere else, or a
view under it moves.

```rust
#[test]
fn the_menu_drops_from_its_button_and_the_panels_over_the_page() {
    assert_eq!(BUTTON_STEP, 38, "a 34 px button and the bar's 4 px gap (index.html)");
    let menu = |height: u32, w: u32| Rect { x: w - BAR_INSET - BUTTON_STEP - MENU_WIDTH, y: BAR_HEIGHT, width: MENU_WIDTH, height };
    assert_eq!(popup_panel(Popup::Menu, 196, 1200, 800), menu(196, 1200));
    assert_eq!(popup_panel(Popup::Menu, 196, 10, 10), menu(196, MIN_WIDTH), "the minimum");
    let clear = popup_panel(Popup::ClearData, 0, 1200, 800);
    assert_eq!(clear, Rect { x: (1200 - CLEAR_WIDTH) / 2, y: BAR_HEIGHT + PANEL_GAP, width: CLEAR_WIDTH, height: CLEAR_HEIGHT });
    let keys = popup_panel(Popup::Shortcuts, 0, 1200, 800);
    let height = SHORTCUTS_HEIGHT.min(800 - BAR_HEIGHT - 2 * PANEL_GAP);
    assert_eq!(keys, Rect { x: (1200 - SHORTCUTS_WIDTH) / 2, y: BAR_HEIGHT + PANEL_GAP, width: SHORTCUTS_WIDTH, height });
    let small = popup_panel(Popup::Shortcuts, 0, MIN_WIDTH, MIN_HEIGHT);
    assert_eq!(small, Rect { x: PANEL_GAP, y: BAR_HEIGHT + PANEL_GAP, width: MIN_WIDTH - 2 * PANEL_GAP, height: MIN_HEIGHT - BAR_HEIGHT - 2 * PANEL_GAP });
    let clear = popup_panel(Popup::ClearData, 0, MIN_WIDTH, MIN_HEIGHT);
    assert!(clear.x + clear.width <= MIN_WIDTH && clear.y + clear.height <= MIN_HEIGHT, "Clear fits at the minimum");
    let mut ui = sample_ui();
    let closed = ui.layout(1200, 800);
    assert_eq!(closed.popup, None);
    assert_eq!(ui.popup_place(1200, 800), None);
    for popup in [Popup::Menu, Popup::ClearData, Popup::Shortcuts] {
        assert!(ui.open_popup(popup));
        let open = ui.layout(1200, 800);
        assert_eq!(open.popup, Some(popup_panel(popup, ui.menu_height(), 1200, 800)), "{popup:?}");
        assert_eq!(open.popup, ui.popup_place(1200, 800), "{popup:?}");
        assert_eq!(Arrangement { popup: None, ..open }, closed, "nothing else moves ({popup:?})");
    }
}
```

Each level of the ☰ menu is as tall as its rows and lines
(`menu_box_height`: `MENU_PADDING` above and below, `MENU_ROW` a row,
`MENU_SEPARATOR` a line). With every item shown (`menu_level_heights`),
the top level is its seven submenus, a line, Settings…, a line and
Quit: 255 px; File is its header and eight items in four groups, 3
lines: 264; Edit 112; View and History, as tall, a header and eight
items in four groups (View holds nine, but its Edit/Preview toggle and
Open as Table are for different kinds of page, `on_markdown`, so a
level shows eight at most): 264; Develop its header, three inspector
items, the two caches', the User Agent's row and Open Terminal, in four
groups: 239; the User Agent its header and seven: 212; Window 87; Help
62. The tallest fits under the bar of a window of
the first size, 1200 by 800, with room to spare, and of the minimum
size, 320 px tall, `BAR_INSET` kept below it: the menu never
scrolls (the Human, 2026-12-05; one menu of every item had to scroll at
800 px). The height `Ui::menu_height` gives is the shown level's, with
only the items that apply. This fails if a level is measured otherwise,
or the tallest no longer fits.

```rust
#[test]
fn each_level_of_the_menu_fits_unscrolled() {
    assert_eq!(menu_box_height(7, 1), 2 * MENU_PADDING + 7 * MENU_ROW + MENU_SEPARATOR);
    let heights = menu_level_heights();
    assert_eq!(
        heights,
        [
            (None, 255),
            (Some("File"), 264),
            (Some("Edit"), 112),
            (Some("View"), 264),
            (Some("History"), 264),
            (Some("Develop"), 239),
            (Some(USER_AGENT_MENU), 212),
            (Some("Window"), 87),
            (Some("Help"), 62),
        ]
    );
    let tallest = heights.iter().map(|&(_, h)| h).max().expect("levels");
    assert!(tallest <= 800 - BAR_HEIGHT - BAR_INSET, "the first size: {tallest}");
    assert!(tallest <= MIN_HEIGHT - BAR_HEIGHT - BAR_INSET, "even the minimum: {tallest}");
    let mut ui = sample_ui();
    assert!(ui.open_popup(Popup::Menu));
    let (submenus, items) = ui.button_menu(System::Linux);
    let rows = submenus.iter().filter(|s| s.parent.is_none()).count() + items.iter().map(Vec::len).sum::<usize>();
    assert_eq!(items.len(), 2, "Settings…, then Quit below a line");
    assert_eq!(ui.menu_height(), menu_box_height(rows, 2), "the top level, as shown now");
    assert!(ui.open_submenu(Some("File")));
    let file = ui.button_menu(System::Linux).0.into_iter().find(|s| s.title == "File").expect("File shown");
    let n: usize = file.groups.iter().map(Vec::len).sum();
    assert_eq!(ui.menu_height(), menu_box_height(1 + n, file.groups.len() - 1), "File, as shown now");
    assert!(ui.menu_height() < 264, "nothing shown: File holds fewer items than all ({})", ui.menu_height());
    assert!(heights.iter().all(|&(_, h)| h <= tallest));
}
```

What the view is sent (`Ui::popup_state`), nothing while none is open:
for the menu, the level shown, the submenus of `BUTTON_MENU` in order,
and its own items, each item with its command's name, the title
`menu_items` gives it now, its key as the system writes it (none for an
item without one) and whether it applies now (greyed where not); but
only the items for the active viewer's kind (`MenuItemState::kind`, the
same rule's other half, the Human, 2026-12-05): a group left empty is
dropped, so no line is doubled or left at an end, and a submenu left
empty is hidden. With nothing selected (the empty view's launcher), Edit
is hidden, as are History's Back, Forward and the favorites' items,
while Reopen Closed Lane and Close Lane are there, greyed; on a web page
Edit is shown, Back is there but greyed (nothing before), and View holds
Reload and the zoom but not the Edit/Preview toggle; on a Markdown page
View holds the toggle and File Save As…, which a web page's
don't, and Edit's find, the zoom and Print are there, greyed (not built
for its view yet). For Clear Browsing Data…, which
of the three are checked to start with: all three, as Chrome's dialog
starts; for Keyboard Shortcuts, `shortcuts`. This fails if an item not
for the viewer's kind is sent, or one that is isn't, or its title, key
or greying differs from the model's, or an empty group or submenu is
sent, or a choice starts unchecked.

```rust
#[test]
fn the_popup_is_sent_the_items_for_the_kind_greyed_by_the_moment() {
    let mut ui = sample_ui();
    assert_eq!(ui.popup_state(System::Linux), None);
    let menu = |ui: &Ui, system: System| match ui.popup_state(system) {
        Some(PopupState::Menu { level, submenus, items }) => (level, submenus, items),
        other => panic!("the menu's state: {other:?}"),
    };
    let names = |submenus: &[Submenu]| -> Vec<(&'static str, Vec<Vec<&'static str>>)> {
        submenus.iter().map(|s| (s.title, s.groups.iter().map(|g| g.iter().map(|e| e.command).collect()).collect())).collect()
    };
    let greyed = |submenus: &[Submenu]| -> Vec<&'static str> {
        submenus.iter().flat_map(|s| s.groups.iter().flatten()).filter(|e| !e.enabled).map(|e| e.command).collect()
    };
    for system in [System::Linux, System::Mac] {
        assert!(ui.open_popup(Popup::Menu) || ui.popup() == Some(Popup::Menu));
        let (level, submenus, own) = menu(&ui, system);
        assert_eq!(level, None, "it opens at the top level");
        let items = items(&ui, system);
        for entry in submenus.iter().flat_map(|s| s.groups.iter().flatten()).chain(own.iter().flatten()).filter(|e| e.submenu.is_none()) {
            let command = Command::from_name(entry.command).expect("a command's name");
            assert_eq!(entry.checked, items[&command].checked, "{system:?} {command:?}");
            assert_eq!(entry.title, items[&command].title, "{system:?} {command:?}");
            assert_eq!(entry.enabled, items[&command].enabled, "{system:?} {command:?}");
            assert_eq!(entry.key, chord(system, command).map(|k| key_label(system, k)).unwrap_or_default(), "{system:?} {command:?}");
        }
        for (title, entries) in BUTTON_MENU {
            for command in entries.iter().flatten() {
                let title = command.submenu().unwrap_or(title);
                let sent = submenus.iter().any(|s| s.title == title && s.groups.iter().flatten().any(|e| e.command == command.name()));
                assert_eq!(sent, items[command].kind, "{system:?} {title} {command:?}: sent where it is for the kind");
                assert!(items[command].kind || !items[command].enabled, "{system:?} {command:?}: never enabled outside its kind");
            }
        }
        for s in &submenus {
            assert!(!s.groups.is_empty() && s.groups.iter().all(|g| !g.is_empty()), "{system:?} {}: no empty group", s.title);
        }
        let own: Vec<Vec<&str>> = own.iter().map(|g| g.iter().map(|e| e.command).collect()).collect();
        assert_eq!(own, [vec!["settings"], vec!["quit"]], "{system:?}: Settings…, then Quit below a line");
        let quit = &items[&Command::Quit];
        assert!(quit.enabled, "{system:?}: Quit always applies");
        assert_eq!(quit.title, if system == System::Mac { "Quit Mako" } else { "Quit" }, "{system:?}");
    }
    let (_, submenus, _) = menu(&ui, System::Linux);
    assert_eq!(
        names(&submenus),
        [
            ("File", vec![vec!["new-row", "new-document", "reopen-closed-row"], vec!["open-file", "open-address"], vec!["close-row"]]),
            ("View", vec![vec!["toggle-rows", "show-downloads"]]),
            ("History", vec![vec!["home"], vec!["show-history", "show-favorites"], vec!["clear-browsing-data"]]),
            ("Window", vec![vec!["next-row", "previous-row"]]),
            ("Help", vec![vec!["keyboard-shortcuts"]]),
        ],
        "nothing selected, the launcher's kind: Edit is hidden, and no line is left at an end or doubled"
    );
    let g = greyed(&submenus);
    assert!(g.contains(&"reopen-closed-row") && g.contains(&"close-row"), "there, but greyed by the moment ({g:?})");
    assert!(ui.rows.select("r4"));
    ui.bar(BarPage { url: "https://p2.example/".into(), ..BarPage::default() }, false, false);
    let (_, page, _) = menu(&ui, System::Linux);
    let g = greyed(&page);
    let page = names(&page);
    let sub = |all: &[(&'static str, Vec<Vec<&'static str>>)], t: &str| -> Vec<&'static str> {
        all.iter().find(|(n, _)| *n == t).map(|(_, g)| g.concat()).unwrap_or_default()
    };
    assert_eq!(sub(&page, "Edit"), ["find", "find-next", "find-previous"], "a web page: Edit is shown");
    assert!(sub(&page, "History").contains(&"back") && g.contains(&"back"), "Back is there, greyed: nothing before ({g:?})");
    assert!(sub(&page, "View").contains(&"reload") && sub(&page, "View").contains(&"zoom-in") && sub(&page, "View").contains(&"actual-size"));
    assert!(g.contains(&"actual-size") && g.contains(&"stop"), "at the default zoom, not loading: greyed ({g:?})");
    assert!(!sub(&page, "View").contains(&"toggle-preview") && !sub(&page, "File").contains(&"save-as"));
    ui.bar(
        BarPage { url: "file:///home/a/notes.md".into(), markdown: true, markdown_mode: Some(Mode::Preview), ..BarPage::default() },
        false,
        false,
    );
    let (_, md, _) = menu(&ui, System::Linux);
    let md = names(&md);
    assert!(sub(&md, "View").contains(&"toggle-preview"), "a Markdown page: the Edit/Preview toggle ({md:?})");
    assert!(sub(&md, "File").contains(&"save-as"), "a Markdown page: Save As… ({md:?})");
    let (_, md_subs, _) = menu(&ui, System::Linux);
    let g = greyed(&md_subs);
    assert_eq!(sub(&md, "Edit"), ["find", "find-next", "find-previous"], "Edit is shown on a Markdown page ({md:?})");
    for c in ["print", "find", "find-next", "find-previous", "zoom-in", "zoom-out", "actual-size"] {
        assert!(g.contains(&c), "{c}: there, greyed on a Markdown page (not built for it yet) ({g:?})");
    }
    assert!(ui.open_popup(Popup::ClearData));
    assert_eq!(ui.popup_state(System::Linux), Some(PopupState::ClearData { history: true, cookies: true, cache: true }));
    assert!(ui.open_popup(Popup::Shortcuts));
    assert_eq!(ui.popup_state(System::Linux), Some(PopupState::Shortcuts(shortcuts(System::Linux, false))));
    ui.set_settings(super::Settings { develop: true, ..ui.settings.clone() });
    assert_eq!(ui.popup_state(System::Linux), Some(PopupState::Shortcuts(shortcuts(System::Linux, true))), "the Develop keys, with it on");
}
```

The ☰ menu shows one level at a time (`Ui::open_submenu`): a submenu
by its title, only while the menu is open and only one shown now (a
hidden one, or a title that isn't one, changes nothing); `None` goes
back to the top level. The menu opens at its top level, the level is
forgotten when it closes, and a level whose submenu becomes hidden
while it is shown gives way to the top level, the height with it, and
is forgotten: the submenu coming back doesn't reopen it. This fails if
a hidden or unknown submenu can be shown, or a level outlives the menu
or its submenu's hiding.

```rust
#[test]
fn the_menu_shows_one_level_at_a_time() {
    let level = |ui: &Ui| match ui.popup_state(System::Linux) {
        Some(PopupState::Menu { level, .. }) => level,
        other => panic!("the menu's state: {other:?}"),
    };
    let mut ui = sample_ui();
    assert!(!ui.open_submenu(Some("File")), "no menu open");
    assert!(ui.open_popup(Popup::Menu));
    let top = ui.menu_height();
    assert!(!ui.open_submenu(None), "at the top level already");
    assert!(!ui.open_submenu(Some("Edit")), "nothing shown: Edit is hidden");
    assert!(!ui.open_submenu(Some("Bookmarks")), "not a submenu");
    assert!(ui.open_submenu(Some("History")));
    assert_eq!(level(&ui), Some("History"));
    assert_ne!(ui.menu_height(), top, "the box is the level's height");
    assert!(!ui.open_submenu(Some("History")), "shown already");
    assert!(ui.open_submenu(None));
    assert_eq!((level(&ui), ui.menu_height()), (None, top));
    assert!(ui.open_submenu(Some("File")));
    assert_eq!(ui.close_popup(), Some(Popup::Menu));
    assert!(ui.open_popup(Popup::Menu));
    assert_eq!(level(&ui), None, "it opens at the top level");
    assert!(ui.rows.select("r4"));
    ui.bar(BarPage { url: "https://p2.example/".into(), ..BarPage::default() }, false, false);
    assert!(ui.open_submenu(Some("Edit")), "a web page: Edit is shown");
    assert!(ui.close_panels() && ui.open_popup(Popup::Menu) && ui.open_submenu(Some("Edit")));
    ui.rows.new_launcher();
    ui.bar(BarPage::default(), false, false);
    assert_eq!(level(&ui), None, "the launcher under it hides Edit: the top level is shown");
    assert_eq!(ui.menu_height(), menu_box_height(ui.button_menu(System::Linux).0.len() + 2, 2));
    assert!(ui.rows.select("r4"));
    ui.bar(BarPage { url: "https://p2.example/".into(), ..BarPage::default() }, false, false);
    assert!(ui.button_menu(System::Linux).0.iter().any(|s| s.title == "Edit"), "Edit is shown again");
    assert_eq!(level(&ui), None, "the hidden level was forgotten: it doesn't come back with its submenu");
}
```

The view's messages are its own (`parse_popup`, `PopupMessage`): it may
say it is `ready`, ask to `close` (its Escape), choose a menu item
(`command`, naming a command by its name, which must be one), ask to
`clear` what is checked (`history`, `cookies` and `cache`, each given),
and say it is laid out for the state it was sent (`laid-out`, with that
state's number, `seq`; T9a's review, round 1).
It may also ask for a level of the ☰ menu (`submenu`, a submenu's title
or `null` for the top level, given either way). This fails if an
unknown command or submenu, a missing or extra field, or another view's
message is read.

```rust
#[test]
fn the_popups_messages_are_a_closed_set() {
    assert_eq!(parse_popup(r#"{"type":"ready"}"#), Some(PopupMessage::Ready {}));
    assert_eq!(parse_popup(r#"{"type":"close"}"#), Some(PopupMessage::Close {}));
    assert_eq!(parse_popup(r#"{"type":"laid-out","seq":3}"#), Some(PopupMessage::LaidOut { seq: 3 }));
    assert_eq!(parse_popup(r#"{"type":"laid-out"}"#), None, "it names the state it was laid out for");
    assert_eq!(parse_popup(r#"{"type":"laid-out","seq":-1}"#), None);
    assert_eq!(parse_popup(r#"{"type":"command","command":"new-row"}"#), Some(PopupMessage::Command { command: Command::NewRow }));
    assert_eq!(
        parse_popup(r#"{"type":"command","command":"clear-browsing-data"}"#),
        Some(PopupMessage::Command { command: Command::ClearBrowsingData })
    );
    assert_eq!(parse_popup(r#"{"type":"command","command":"quit"}"#), Some(PopupMessage::Command { command: Command::Quit }));
    assert_eq!(parse_popup(r#"{"type":"command","command":"exit"}"#), None, "not a command");
    assert_eq!(parse_popup(r#"{"type":"command","command":3}"#), None);
    assert_eq!(parse_popup(r#"{"type":"command"}"#), None);
    assert_eq!(parse_popup(r#"{"type":"submenu","menu":"File"}"#), Some(PopupMessage::Submenu { menu: Some("File") }));
    assert_eq!(parse_popup(r#"{"type":"submenu","menu":"Develop"}"#), Some(PopupMessage::Submenu { menu: Some("Develop") }));
    assert_eq!(
        parse_popup(r#"{"type":"submenu","menu":"User Agent"}"#),
        Some(PopupMessage::Submenu { menu: Some(USER_AGENT_MENU) }),
        "a submenu of a submenu, by its title"
    );
    assert_eq!(
        parse_popup(r#"{"type":"command","command":"user-agent-chrome"}"#),
        Some(PopupMessage::Command { command: Command::UserAgent(UserAgent::Chrome) })
    );
    assert_eq!(parse_popup(r#"{"type":"submenu","menu":null}"#), Some(PopupMessage::Submenu { menu: None }));
    assert_eq!(parse_popup(r#"{"type":"submenu"}"#), None, "the level is given, even the top");
    assert_eq!(parse_popup(r#"{"type":"submenu","menu":"Bookmarks"}"#), None, "not a submenu");
    assert_eq!(parse_popup(r#"{"type":"submenu","menu":"file"}"#), None, "by its title");
    assert_eq!(parse_popup(r#"{"type":"submenu","menu":1}"#), None);
    assert_eq!(parse_popup(r#"{"type":"submenu","menu":"File","x":1}"#), None);
    assert_eq!(
        parse_popup(r#"{"type":"clear","history":true,"cookies":false,"cache":true}"#),
        Some(PopupMessage::Clear { history: true, cookies: false, cache: true })
    );
    assert_eq!(parse_popup(r#"{"type":"clear","history":true,"cookies":false}"#), None, "each choice given");
    assert_eq!(parse_popup(r#"{"type":"clear","history":true,"cookies":false,"cache":true,"x":1}"#), None);
    assert_eq!(parse_popup(r#"{"type":"close","x":1}"#), None);
    assert_eq!(parse_popup(r#"{"type":"toggle-downloads"}"#), None, "not the bar's messages");
    assert_eq!(parse(r#"{"type":"toggle-menu"}"#), Some(ChromeMessage::ToggleMenu {}));
    assert_eq!(parse(r#"{"type":"open-settings"}"#), Some(ChromeMessage::OpenSettings {}));
    assert_eq!(parse(r#"{"type":"open-settings","x":1}"#), None);
    assert_eq!(parse(r#"{"type":"toggle-settings"}"#), None, "Settings is a window now: the Mac's ☰ only opens it");
    assert_eq!(parse(r#"{"type":"close-settings"}"#), None, "nothing hangs from the ☰ button to close");
    assert_eq!(parse(r#"{"type":"close-popup"}"#), Some(ChromeMessage::ClosePopup {}));
    assert_eq!(parse(r#"{"type":"command","command":"new-row"}"#), None, "the bar has no menu items");
}
```

`items` is the menu items as `Ui::menu_items` gives them, by command.

```rust
fn items(ui: &Ui, system: System) -> std::collections::HashMap<Command, MenuItemState> {
    let all = ui.menu_items(system);
    assert_eq!(all.len(), Command::ALL.len(), "one item per command");
    all.into_iter().map(|i| (i.command, i)).collect()
}
```

`enabled` is the commands whose items are enabled.

```rust
fn enabled(ui: &Ui, system: System) -> HashSet<Command> {
    items(ui, system).into_values().filter(|i| i.enabled).map(|i| i.command).collect()
}
```

An item is greyed where it doesn't apply to the active viewer (D180),
judged from the bar's state last sent, which says what the active viewer
is: Reload for a web page (or a failed load's error page), Back and
Forward where the page can go, Stop while it loads; a Markdown page as
a web page at its file's address, but for find, zoom and printing, which
don't act on it; none of the four for
a terminal or the launcher, or with nothing shown; Add to Favorites
where the star applies (M6 T16: a web page that can be starred, not its
error page); Close row and Home
only with something shown, and Home not on the launcher; Reopen only
with a page to reopen; Next and Previous only with a row to go to among
the rows the pane draws (a collapsed section's hidden rows don't count,
from outside it or from its selected row drawn under its header), a
terminal's included on both systems (on the Mac by ⇧⌘] and ⇧⌘[), though
there the Mac's second keys, ⌃Tab and ⌃⇧Tab, are greyed (`second_key`:
their hidden items, so the key goes on to the terminal), and Linux's
Ctrl+Page Down and Up are not; New row, Open address, the rows pane, the
downloads, Settings… (T9b) and Quit (W5 tasks 10 and 11) always, and Show History and Show
Favorites (M6 T36); Add Lane to Favorites only on a lane of two or
three web pages (under "The favorites"). An item's second key applies only
where the item does, and only Next and Previous row have one. This
fails if an item is enabled where it does nothing, or greyed where it
acts, or ⌃Tab is taken from a terminal.

```rust
#[test]
fn an_item_is_greyed_where_it_does_not_apply() {
    use Command::*;
    let always: HashSet<Command> =
        [NewRow, NewDocument, OpenFile, OpenAddress, ToggleRows, ShowDownloads, ClearBrowsingData, KeyboardShortcuts, Settings, Quit, ShowHistory, ShowFavorites]
            .into();
    let mut ui = sample_ui();
    assert_eq!(enabled(&ui, System::Mac), always.iter().copied().chain([NextRow, PreviousRow]).collect(), "nothing shown");

    assert!(ui.rows.select("r4"));
    ui.bar(BarPage { url: "https://p2.example/".into(), can_go_back: true, ..BarPage::default() }, false, false);
    let on = enabled(&ui, System::Linux);
    let page_only = [Print, Find, FindNext, FindPrevious, UseSelectionForFind, ZoomIn, ZoomOut];
    assert_eq!(
        on,
        always.iter().copied().chain([CloseRow, Home, Reload, Back, NextRow, PreviousRow, ToggleFavorite]).chain(page_only).collect(),
        "a web page: Actual Size is greyed at actual size"
    );
    ui.bar(BarPage { url: "https://p2.example/".into(), loading: true, can_go_forward: true, ..BarPage::default() }, false, false);
    let on = enabled(&ui, System::Linux);
    assert!(on.contains(&Stop) && on.contains(&Forward) && !on.contains(&Back), "{on:?}");
    ui.bar(BarPage { url: "https://p2.example/".into(), refused: true, can_reload: true, can_go_back: true, ..BarPage::default() }, false, false);
    let on = enabled(&ui, System::Linux);
    assert!(on.contains(&Reload) && on.contains(&Back) && !on.contains(&Stop), "a failed load's error page: {on:?}");
    assert!(!on.contains(&ToggleFavorite), "nothing to star on an error page");
    ui.bar(BarPage { url: "https://p2.example/".into(), refused: true, ..BarPage::default() }, false, false);
    assert!(!enabled(&ui, System::Linux).contains(&Reload), "a refused address's error page");
    let markdown = ui.bar(BarPage { url: "file:///n/a.md".into(), markdown: true, ..BarPage::default() }, false, false).unwrap();
    assert_eq!((markdown.url.as_str(), markdown.markdown, markdown.starrable), ("file:///n/a.md", true, true), "its file's address");
    for system in [System::Linux, System::Mac] {
        assert_eq!(
            enabled(&ui, system),
            always.iter().copied().chain([CloseRow, Home, Reload, NextRow, PreviousRow, ToggleFavorite]).collect(),
            "a Markdown page on {system:?}: Reload, but no find, zoom or printing"
        );
    }

    assert!(ui.rows.select("r1"));
    ui.bar(BarPage { folder: "~".into(), ..BarPage::default() }, false, false);
    let linux = enabled(&ui, System::Linux);
    assert_eq!(linux, always.iter().copied().chain([CloseRow, Home, NextRow, PreviousRow]).collect(), "a terminal");
    let mac = enabled(&ui, System::Mac);
    assert_eq!(mac, always.iter().copied().chain([CloseRow, Home, NextRow, PreviousRow]).collect(), "a terminal, on the Mac: ⇧⌘] leaves it");
    let second = |ui: &Ui, system| -> HashSet<Command> { items(ui, system).into_values().filter(|i| i.second_key).map(|i| i.command).collect() };
    assert_eq!(second(&ui, System::Mac), HashSet::new(), "a terminal, on the Mac: ⌃Tab is its own");
    assert_eq!(second(&ui, System::Linux), [NextRow, PreviousRow].into(), "a terminal, on Linux: Ctrl+Page Down leaves it");
    assert!(ui.rows.select("r4"));
    ui.bar(BarPage { url: "https://p2.example/".into(), ..BarPage::default() }, false, false);
    for system in [System::Linux, System::Mac] {
        assert_eq!(second(&ui, system), [NextRow, PreviousRow].into(), "{system:?}: a web page, both keys");
    }
    assert!(ui.rows.select("r1"));
    ui.bar(BarPage { folder: "~".into(), ..BarPage::default() }, false, false);

    let launcher = ui.rows.new_launcher();
    ui.bar(BarPage::default(), false, false);
    assert!(!enabled(&ui, System::Linux).contains(&Home), "the launcher is home already");
    assert!(!ui.rows.can_reopen());
    assert!(ui.rows.close(&launcher) && ui.rows.close("p2"));
    ui.bar(BarPage::default(), false, false);
    assert!(enabled(&ui, System::Linux).contains(&ReopenClosedRow), "a closed web page to reopen");

    let mut one = Ui::new(Navigator::from_rows(vec![row("x1", page("x2", Kind::Page), None)]), String::new());
    assert!(enabled(&one, System::Linux).contains(&NextRow), "one row, not selected: Next selects it");
    assert!(one.rows.select("x1"));
    one.bar(BarPage { url: "https://x2.example/".into(), ..BarPage::default() }, false, false);
    let on = enabled(&one, System::Linux);
    assert!(!on.contains(&NextRow) && !on.contains(&PreviousRow), "one row, selected: nowhere to go");
    assert!(items(&one, System::Mac).values().all(|i| !i.second_key), "a greyed item's second key is greyed too");

    let items = vec![loose(row("x1", page("x2", Kind::Page), None)), section("s1", "A", vec![row("x3", page("x4", Kind::Page), None)])];
    let mut two = Ui::new(Navigator::from_items(items), String::new());
    assert!(two.rows.set_collapsed("s1", true) && two.rows.select("x1"));
    two.bar(BarPage { url: "https://x2.example/".into(), ..BarPage::default() }, false, false);
    assert!(!enabled(&two, System::Linux).contains(&NextRow), "the other row in a collapsed section: nowhere to go");
    assert!(two.rows.select("x3"));
    two.bar(BarPage { url: "https://x4.example/".into(), ..BarPage::default() }, false, false);
    assert!(enabled(&two, System::Linux).contains(&NextRow), "from inside it, the loose row is there to go to");

    let items = vec![section("s1", "A", vec![row("x1", page("x2", Kind::Page), None), row("x3", page("x4", Kind::Page), None)])];
    let mut shown = Ui::new(Navigator::from_items(items), String::new());
    assert!(shown.rows.set_collapsed("s1", true) && shown.rows.select("x1"));
    shown.bar(BarPage { url: "https://x2.example/".into(), ..BarPage::default() }, false, false);
    let on = enabled(&shown, System::Linux);
    assert!(
        !on.contains(&NextRow) && !on.contains(&PreviousRow),
        "the selected row drawn under its collapsed header, its sibling hidden, no other row: nowhere to go"
    );
}
```

The rows pane's and the downloads' items say what they will do: Show
while closed, Hide while open, as the Mac's own items do. The others
have one title each. This fails if the title doesn't follow the pane or
the list.

```rust
#[test]
fn the_panes_and_the_downloads_items_say_what_they_will_do() {
    let mut ui = sample_ui();
    let title = |ui: &Ui, c| items(ui, System::Mac)[&c].title;
    assert_eq!(title(&ui, Command::ToggleRows), "Show Sidebar");
    assert_eq!(title(&ui, Command::ShowDownloads), "Show Downloads");
    ui.toggle_pane();
    ui.open_right(RightTab::Downloads);
    assert_eq!(title(&ui, Command::ToggleRows), "Hide Sidebar");
    assert_eq!(title(&ui, Command::ShowDownloads), "Hide Downloads");
    assert_eq!(title(&ui, Command::NewRow), "New Lane");
    assert_eq!(title(&ui, Command::ReopenClosedRow), "Reopen Closed Lane");
    assert_eq!(title(&ui, Command::OpenAddress), "Open Address");
    assert_eq!(title(&ui, Command::NextRow), "Next Lane");
}
```

## Find, zoom and printing (D139; M5 part 2 T5)

These tests check find in page, zoom and printing (`ui.md`, "Find, zoom
and printing"), written before their code (M5 part 2, T5), against this
shape:

- `ZOOM_LEVELS` is the zoom's steps, Chrome's and Safari's between half
  and three times; `DEFAULT_ZOOM` is actual size, 1, the setting's
  default; the Default zoom setting (`Ui::settings.zoom`) is the level
  Actual Size goes back to and a page starts at. `Ui::zoom(page, command)`
  steps a page's zoom for Zoom In, Zoom Out or Actual Size and gives the
  new level if it changed; `Ui::zoom_of(page)` is a page's level, each
  page its own, held on the page (`Page::zoom`), so a page closed takes
  it and one made anew in its place (Home made it the launcher) has none;
  `Navigator::set_zoom` sets it, on web pages only.
- `Ui::find` is the find bar (`FindBar`): `open(page, view)` opens it
  for a page's view (and gives it the keyboard), `close()` closes it and
  gives the page it was for, `page()` is that page while open and
  `view()` the view it was opened on; `Ui::follow_find()` closes it when
  the active viewer is no longer its page. Its `state` (`FindState`) is
  what was searched and what the engine answered: `search(text)` asks,
  `answer(FindAnswer)` takes an answer (`Found`, for a search or a move
  to the next or the previous match, or `Counted`), each naming the text
  the engine was finding, and `status()` is the bar's words
  ("3 matches", "No matches", or nothing).
- `find_bar(page)` is the bar's place over a page's place;
  `Arrangement::find` is it while the bar is open for the focused page.
- `parse_find` reads the find bar's messages (`FindMessage`): `ready`,
  `search` with its `text`, `next`, `previous` and `close`.

### Zoom

The zoom steps through Chrome's and Safari's levels, from half to three
times, and stops at either end; Actual Size goes back to the default.
Each web page has its own level: zooming one leaves the others as they
were. A level goes with its page: a page closed takes it, and one made
the launcher (Home) loses it; only a web page is zoomed. This fails if a
step skips or repeats a level, goes past an end, one page's zoom changes
another's, or a terminal holds a level.

```rust
#[test]
fn zoom_steps_through_the_browsers_levels_per_page() {
    assert_eq!(ZOOM_LEVELS, [0.5, 0.67, 0.75, 0.8, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0]);
    assert_eq!(DEFAULT_ZOOM, 1.0);
    let mut ui = sample_ui();
    assert_eq!(ui.settings.zoom, DEFAULT_ZOOM);
    assert_eq!(ui.zoom_of("p2"), 1.0, "a page starts at the default");
    let mut ups = Vec::new();
    while let Some(level) = ui.zoom("p2", Command::ZoomIn) {
        ups.push(level);
    }
    assert_eq!(ups, [1.1, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0], "up to three times, then no change");
    assert_eq!(ui.zoom_of("p2"), 3.0);
    assert_eq!(ui.zoom_of("e1"), 1.0, "another page keeps its own");
    assert_eq!(ui.zoom("p2", Command::ActualSize), Some(1.0));
    assert_eq!(ui.zoom("p2", Command::ActualSize), None, "at actual size already");
    let mut downs = Vec::new();
    while let Some(level) = ui.zoom("e1", Command::ZoomOut) {
        downs.push(level);
    }
    assert_eq!(downs, [0.9, 0.8, 0.75, 0.67, 0.5], "down to half, then no change");
    assert_eq!(ui.zoom_of("p2"), 1.0, "the first page's own, untouched");
    assert_eq!(ui.zoom("e1", Command::Reload), None, "only the zoom's commands zoom");

    ui.settings.zoom = 1.25;
    assert_eq!(ui.zoom_of("e3"), 1.25, "a page not zoomed is at the default (T9's seam)");
    assert_eq!(ui.zoom("e1", Command::ActualSize), Some(1.25), "Actual Size is the default");
    assert_eq!(ui.zoom("e1", Command::ZoomIn), Some(1.5));
    ui.settings.zoom = 1.0;
    assert_eq!(ui.zoom("e3", Command::ZoomIn), Some(1.1));
    assert!(ui.rows.close("e3"));
    assert_eq!(ui.zoom_of("e3"), 1.0, "a closed page's level is gone");
    assert_eq!(ui.zoom_of("e1"), 1.5, "a living page's is kept");
    assert_eq!(ui.zoom("p1", Command::ZoomIn), None, "a terminal isn't zoomed");
    assert_eq!(ui.rows.page("p1").unwrap().zoom, None);

    // M5's review (B5): a page that becomes the launcher (Home) is no
    // longer the page that was zoomed; the next page typed there starts
    // at the default.
    assert!(ui.rows.home("e1"));
    assert_eq!(ui.zoom_of("e1"), 1.0, "Home drops the page's level");
    assert!(ui.rows.select("r2"));
    assert_eq!(ui.rows.typed("https://a.example/"), "e1");
    assert_eq!(ui.zoom_of("e1"), 1.0, "the page typed there starts at the default");
    assert_eq!(ui.zoom("e1", Command::ZoomIn), Some(1.1));
    assert_eq!(ui.rows.typed("https://b.example/"), "e1");
    assert_eq!(ui.zoom_of("e1"), 1.1, "a web page keeps its level through a typed address");
}
```

A page's level is saved with it (the Human's ruling of 2026-11-24): a
zoomed page reads back from the file at its level, and one at the
default with none. A zoom read that the operations couldn't have made is
dropped on reading, the page at the default and the file read: on a
terminal or a launcher, outside the levels' range, or not a number; and
an older version's zoom is dropped too. This fails if a level is lost
through the file, or a bad one is kept or makes the file damaged.

```rust
#[test]
fn a_pages_zoom_is_saved_and_a_bad_one_dropped_on_reading() {
    let mut ui = Ui::new(file_sample(), String::new());
    assert_eq!(ui.zoom("e4", Command::ZoomOut), Some(0.9));
    let again = Ui::new(reload(&ui.rows), String::new());
    assert_eq!(again.zoom_of("e4"), 0.9);
    assert_eq!(again.rows.page("e5").unwrap().zoom, None, "a page at the default holds none");
    assert!(!again.rows.to_toml().contains("zoom = 1.0"), "nor is one written");

    let one = |kind: &str, zoom: &str| format!("version = 5\n{}{}zoom = {zoom}\n", item_toml("e1"), page_toml("[item.page]", "e2", kind));
    for (kind, zoom, kept) in [
        ("page", "0.5", true),
        ("page", "3.0", true),
        ("page", "1.33", true),
        ("page", "0.49", false),
        ("page", "3.01", false),
        ("page", "nan", false),
        ("page", "inf", false),
        ("terminal", "1.25", false),
        ("launcher", "1.25", false),
    ] {
        let text = one(kind, zoom);
        let n = Navigator::from_toml(&text).unwrap_or_else(|d| panic!("{kind} {zoom}: {d:?}\n{text}"));
        assert_eq!(n.page("e2").unwrap().zoom.is_some(), kept, "{kind} at {zoom}");
    }
    let v4 = "version = 4\n[[row]]\nid = \"e1\"\nfolder = \"\"\n[[row.page]]\nid = \"e2\"\ntitle = \"\"\nurl = \"https://a.example/\"\nkind = \"page\"\nzoom = 1.25\n";
    assert_eq!(Navigator::from_toml(v4).unwrap().page("e2").unwrap().zoom, None, "an older file holds no zoom");
}
```

### The pane and the window's frame are saved

Whether the pane is open is saved with the navigator, and so is the
window's frame (the Human's ruling of 2026-11-24): a `Ui` from a
navigator read back has the pane as it was, toggled either way, and the
frame. A notice opens the pane whatever the file says. This fails if the
pane or the frame is lost through the file, or the notice is hidden.

```rust
#[test]
fn the_pane_and_the_frame_survive_the_file() {
    let mut ui = Ui::new(file_sample(), String::new());
    assert!(!ui.pane_open(), "a new navigator's pane is closed");
    ui.toggle_pane();
    ui.rows.set_frame(Frame { x: -1600, y: 20, width: 900, height: 700 });
    let again = Ui::new(reload(&ui.rows), String::new());
    assert!(again.pane_open());
    assert_eq!(again.rows.frame(), Some(Frame { x: -1600, y: 20, width: 900, height: 700 }));
    let mut closed = again;
    closed.toggle_pane();
    assert!(!Ui::new(reload(&closed.rows), String::new()).pane_open());
    assert!(!closed.rows.to_toml().contains("pane"), "a closed pane is left out");
    assert!(Ui::new(reload(&closed.rows), "a notice".into()).pane_open(), "a notice opens it");
}
```

A frame is put on a screen (`on_screen`): one on a screen is left as it
is, one partly off its screen moved in, one where no screen is now (an
unplugged monitor's) put on the primary, the first, one larger than the
screen it is put on made no larger, one across two screens kept on the
one it overlaps most, and with no screens known it is left alone. This
fails if a frame ends anywhere but wholly on a screen, or one already on
a screen moves.

```rust
#[test]
fn a_frame_is_put_on_a_screen() {
    let f = |x, y, width, height| Frame { x, y, width, height };
    let primary = f(0, 0, 1440, 900);
    let left = f(-1920, -100, 1920, 1080);
    let screens = [primary, left];
    for (what, frame, want) in [
        ("on the primary", f(40, 30, 1200, 800), f(40, 30, 1200, 800)),
        ("on the left screen", f(-1800, 0, 1200, 800), f(-1800, 0, 1200, 800)),
        ("past the primary's right", f(900, 30, 1200, 800), f(240, 30, 1200, 800)),
        ("above the left screen", f(-1800, -400, 1200, 800), f(-1800, -100, 1200, 800)),
        ("where no screen is", f(5000, 3000, 1200, 800), f(1440 - 1200, 900 - 800, 1200, 800)),
        ("larger than its screen", f(0, 0, 2000, 1200), f(0, 0, 1440, 900)),
        ("mostly on the left", f(-1000, 0, 1200, 800), f(-1200, 0, 1200, 800)),
        ("mostly on the primary", f(-200, 0, 1200, 800), f(0, 0, 1200, 800)),
    ] {
        assert_eq!(on_screen(frame, &screens), want, "{what}");
    }
    assert_eq!(on_screen(f(5000, 3000, 1200, 800), &[]), f(5000, 3000, 1200, 800), "no screens known");
}
```

Find, zoom and print apply to a web page only (D139): greyed for a
terminal, the launcher, an error page and nothing shown. Zoom In is
greyed at three times, Zoom Out at half, Actual Size at the default, as
Safari greys them. This fails if one of them applies where it does
nothing.

```rust
#[test]
fn find_zoom_and_print_apply_to_a_web_page_only() {
    use Command::*;
    let ours = [Print, Find, FindNext, FindPrevious, UseSelectionForFind, ZoomIn, ZoomOut, ActualSize];
    let mut ui = sample_ui();
    for system in [System::Linux, System::Mac] {
        assert!(ours.iter().all(|c| !enabled(&ui, system).contains(c)), "nothing shown");
    }
    assert!(ui.rows.select("r1"));
    ui.bar(BarPage { folder: "~".into(), ..BarPage::default() }, false, false);
    assert!(ours.iter().all(|c| !enabled(&ui, System::Linux).contains(c)), "a terminal");
    ui.rows.new_launcher();
    ui.bar(BarPage::default(), false, false);
    assert!(ours.iter().all(|c| !enabled(&ui, System::Mac).contains(c)), "the launcher");
    assert!(ui.rows.select("r4"));
    ui.bar(BarPage { url: "https://p2.example/".into(), refused: true, can_reload: true, ..BarPage::default() }, false, false);
    assert!(ours.iter().all(|c| !enabled(&ui, System::Linux).contains(c)), "an error page");
    ui.bar(BarPage { url: "https://p2.example/".into(), ..BarPage::default() }, false, false);
    let on = enabled(&ui, System::Mac);
    assert!(ours.iter().all(|c| on.contains(c) == (*c != ActualSize)), "a web page at actual size: {on:?}");
    while ui.zoom("p2", ZoomIn).is_some() {}
    let on = enabled(&ui, System::Mac);
    assert!(!on.contains(&ZoomIn) && on.contains(&ZoomOut) && on.contains(&ActualSize), "at the most: {on:?}");
    while ui.zoom("p2", ZoomOut).is_some() {}
    let on = enabled(&ui, System::Mac);
    assert!(on.contains(&ZoomIn) && !on.contains(&ZoomOut) && on.contains(&ActualSize), "at the least: {on:?}");
    let title = |c| items(&ui, System::Mac)[&c].title;
    assert_eq!(
        [Print, Find, FindNext, FindPrevious, UseSelectionForFind, ZoomIn, ZoomOut, ActualSize].map(title),
        ["Print…", "Find…", "Find Next", "Find Previous", "Use Selection for Find", "Zoom In", "Zoom Out", "Actual Size"]
    );
}
```

Ctrl with `+` is Zoom In too on Linux, as in Chrome and Firefox there:
Ctrl+Shift+= (which types `+`), and the keypad's `+`, and a layout whose
`+` needs no Shift. This fails if only `=` zooms in.

```rust
#[test]
fn ctrl_plus_zooms_in_on_linux() {
    let c = Key::Char;
    assert_eq!(super::command(System::Linux, k(c('+'), "ctrl+shift")), Some(Command::ZoomIn));
    assert_eq!(super::command(System::Linux, k(c('+'), "ctrl")), Some(Command::ZoomIn));
    assert_eq!(super::command(System::Linux, k(c('+'), "")), None);
    assert_eq!(super::command(System::Linux, k(c('+'), "ctrl+alt")), None);
}
```

### The find bar

The find bar is a small strip over the top right of the page it finds
in, hanging from the bar as the ☰ menu does, `FIND_WIDTH` wide
(less on a page too narrow for it, keeping `FIND_INSET` each side) and
`FIND_HEIGHT` tall. It is open for one page, the active viewer: it is
placed only while that page is focused and shown, and `follow_find`
closes it once the active viewer is another (giving the page it was for,
whose highlights go). Nothing else moves while it is open. This fails if
the bar is placed over another page, pushes a page, or stays open for a
page no longer active.

```rust
#[test]
fn the_find_bar_hangs_over_its_page() {
    assert_eq!((FIND_WIDTH, FIND_HEIGHT, FIND_INSET), (360, 40, 8));
    let page = Rect { x: 300, y: BAR_HEIGHT, width: 900, height: 700 };
    assert_eq!(find_bar(page), Rect { x: 300 + 900 - 8 - 360, y: BAR_HEIGHT, width: 360, height: 40 });
    let narrow = Rect { x: 0, y: BAR_HEIGHT, width: 200, height: 700 };
    assert_eq!(find_bar(narrow), Rect { x: 8, y: BAR_HEIGHT, width: 184, height: 40 });
    let sliver = Rect { x: 0, y: BAR_HEIGHT, width: 4, height: 700 };
    assert_eq!(find_bar(sliver), Rect { x: 0, y: BAR_HEIGHT, width: 0, height: 40 }, "no room: nothing, no underflow");

    let mut ui = Ui::new(Navigator::from_rows(vec![row("r1", page_of("a1"), Some(page_of("a2"))), row("r2", page_of("b1"), None)]), String::new());
    assert!(ui.rows.select("r1"));
    let closed = ui.layout(1200, 800);
    assert_eq!(closed.find, None);
    assert_eq!(ui.find.page(), None);
    let focused = ui.rows.focused_page().unwrap().id.clone();
    assert!(ui.find.open(&focused, 7));
    assert_eq!(ui.find.view(), Some(7), "the view it was opened on");
    assert!(ui.find.keyboard(), "opening it gives it the keyboard");
    assert!(!ui.find.open(&focused, 7), "open already");
    assert!(ui.find.open(&focused, 8), "the page's view replaced");
    let open = ui.layout(1200, 800);
    let at = ui.rows.focus_at().unwrap().1;
    assert_eq!(open.find, Some(find_bar(open.pages[at])), "over the focused page's top right");
    assert_eq!((open.pane, open.area, &open.pages, &open.dividers), (closed.pane, closed.area, &closed.pages, &closed.dividers));
    assert_eq!(ui.follow_find(), None, "the active viewer is still its page");
    ui.rows.click(1 - at);
    assert_eq!(ui.follow_find(), Some(focused.clone()), "another page is active: closed, for its page");
    assert_eq!(ui.find.page(), None);
    assert_eq!(ui.layout(1200, 800).find, None);
    let other = ui.rows.focused_page().unwrap().id.clone();
    assert!(ui.find.open(&other, 9));
    ui.find.set_keyboard(false);
    assert!(!ui.find.keyboard(), "a press elsewhere takes the keyboard from it");
    assert!(ui.rows.select("r2"));
    assert_eq!(ui.follow_find(), Some(other.clone()), "another row: closed");
    assert!(ui.find.open("b1", 10));
    assert_eq!(ui.find.close(), Some("b1".to_string()));
    assert_eq!(ui.find.close(), None, "closed already");
    assert_eq!(ui.find.view(), None);
}
```

The right pane floats over the right edge of the page area, where the
find bar of the page under it would be. While it is open and would
cover the bar, the bar is placed `FIND_INSET` in from the pane's left
edge, its width kept, or clamped to the room left of the pane; a page
with no room left of the pane keeps the bar in its own place (raised
over the pane by main). A bar the pane doesn't cover (the left page of
a pair) stays where it was. This fails if the bar is left under the
pane, loses width it has room for, or spills left of its page.

```rust
#[test]
fn the_find_bar_moves_out_from_under_the_notice_pane() {
    let pane = notices_panel(1200, 800);
    let page = Rect { x: 0, y: BAR_HEIGHT, width: 1200, height: 756 };
    let beside = find_bar_beside(page, Some(pane));
    assert_eq!(beside, Rect { x: 900 - 8 - 360, y: BAR_HEIGHT, width: 360, height: 40 }, "left of the pane, as wide");
    assert!(beside.x + beside.width <= pane.x, "nothing of it under the pane");
    assert_eq!(find_bar_beside(page, None), find_bar(page), "no pane: in its own place");
    let left = Rect { x: 0, y: BAR_HEIGHT, width: 600, height: 756 };
    assert_eq!(find_bar_beside(left, Some(pane)), find_bar(left), "not covered: where it was");
    let narrow = Rect { x: 0, y: BAR_HEIGHT, width: 600, height: 356 };
    let small = notices_panel(600, 400);
    assert_eq!(find_bar_beside(narrow, Some(small)), Rect { x: 8, y: BAR_HEIGHT, width: 284, height: 40 }, "clamped to the room left of the pane");
    let under = Rect { x: 300, y: BAR_HEIGHT, width: 300, height: 356 };
    assert_eq!(find_bar_beside(under, Some(small)), find_bar(under), "no room beside it: its own place, over the pane");
    let sliver = Rect { x: 290, y: BAR_HEIGHT, width: 310, height: 356 };
    assert_eq!(find_bar_beside(sliver, Some(small)), find_bar(sliver), "too little room beside it: the same");

    let mut ui = Ui::new(Navigator::from_rows(vec![row("r1", page_of("a1"), None)]), String::new());
    assert!(ui.rows.select("r1"));
    assert!(ui.find.open("a1", 1));
    assert_eq!(ui.layout(1200, 800).find, Some(find_bar(page)));
    ui.open_right(RightTab::Notices);
    let open = ui.layout(1200, 800);
    assert_eq!((open.find, open.notices), (Some(beside), Some(pane)), "the layout places it beside the open pane");
    assert!(ui.find.keyboard(), "and it keeps the keyboard");
}
```

`page_of` is a web page with an id, for the find bar's rows.

```rust
fn page_of(id: &str) -> Page {
    page(id, Kind::Page)
}
```

What the bar says (`FindState::status`) is what the engine answered and
nothing else: how many matches there are, not which one the page shows
(review round 1, A and E: a place counted from the engine's moves didn't
stay true, as WebKit moves the page's selection by itself, and neither
engine says which match is current). Each answer names the text it was
for: one for a text since replaced (the user typed on) is dropped. A
count past the limit is WebKit's `kWKMoreThanMaximumMatchCount`,
`u32::MAX`. Where the engine gives no count (WKWebView), a match found
shows nothing. This fails if the words run ahead of the engine, take an
answer for another text, or claim a place.

```rust
#[test]
fn the_find_bar_says_what_the_engine_answered() {
    let found = |text: &str, found| FindAnswer::Found { text: text.into(), found };
    let counted = |text: &str, count| FindAnswer::Counted { text: text.into(), count };
    let mut f = FindState::default();
    assert_eq!(f.status(), "");
    f.search("apple");
    assert_eq!(f.status(), "", "asked, not answered");
    f.answer(counted("apple", 3));
    assert_eq!(f.status(), "", "counted, not yet found");
    f.answer(found("apple", true));
    assert_eq!(f.status(), "3 matches");
    f.answer(found("apple", true));
    assert_eq!(f.status(), "3 matches", "a move to the next or the previous claims no place");
    f.answer(found("apple", false));
    assert_eq!(f.status(), "No matches", "the engine found none any more");

    f.search("apples");
    assert_eq!(f.status(), "", "a new search starts afresh");
    f.answer(found("apple", true));
    f.answer(counted("apple", 3));
    assert_eq!(f.status(), "", "late answers for the text before are dropped");
    f.answer(counted("apples", 0));
    f.answer(found("apples", false));
    assert_eq!(f.status(), "No matches");

    f.search("pie");
    f.answer(counted("pie", 1));
    f.answer(found("pie", true));
    assert_eq!(f.status(), "1 match");

    f.search("pear");
    f.answer(found("pear", true));
    assert_eq!(f.status(), "", "no count (WKWebView): nothing to say but the match shown");

    assert_eq!(MAX_FIND_MATCHES, 1000);
    f.search("a");
    f.answer(counted("a", u32::MAX));
    f.answer(found("a", true));
    assert_eq!(f.status(), "More than 1000 matches");
    f.search("a");
    f.answer(counted("a", 1000));
    f.answer(found("a", true));
    assert_eq!(f.status(), "1000 matches", "at the limit, counted");

    f.search("");
    assert_eq!(f.status(), "", "no text, no words");
    assert_eq!(f.text(), "");
}
```

The find bar's messages are its own, of a closed set, and a `search`
holds its text, which may be empty (the field emptied). This fails if
another view's message, or an unknown field, is taken.

```rust
#[test]
fn the_find_bars_messages_are_its_own() {
    assert_eq!(parse_find(r#"{"type":"ready"}"#), Some(FindMessage::Ready {}));
    assert_eq!(parse_find(r#"{"type":"search","text":"apple pie"}"#), Some(FindMessage::Search { text: "apple pie".into() }));
    assert_eq!(parse_find(r#"{"type":"search","text":""}"#), Some(FindMessage::Search { text: String::new() }));
    assert_eq!(parse_find(r#"{"type":"next"}"#), Some(FindMessage::Next {}));
    assert_eq!(parse_find(r#"{"type":"previous"}"#), Some(FindMessage::Previous {}));
    assert_eq!(parse_find(r#"{"type":"close"}"#), Some(FindMessage::Close {}));
    for bad in [r#"{"type":"navigate","input":"x"}"#, r#"{"type":"search"}"#, r#"{"type":"next","x":1}"#, "{", ""] {
        assert_eq!(parse_find(bad), None, "{bad}");
    }
    let huge = format!(r#"{{"type":"search","text":"{}"}}"#, "a".repeat(MAX_MESSAGE_BYTES));
    assert_eq!(parse_find(&huge), None, "over the size limit");
}
```

## The settings (D180; M5 part 2 T9b)

These tests check the settings (`ui.md`, "The settings"), written before
their code (M5 part 2, T9 part b), against this shape:

- `Settings` is what the user set: `home` (empty for the launcher, D169,
  or an address as the address field writes it), `downloads` (`None` for
  the system's Downloads folder, D94, or a folder), `zoom` (one of T5's
  `ZOOM_LEVELS`), `appearance` (light, dark or the system's, the
  default; M6 T34), `option_as_meta` (the terminal's Option key as Meta,
  the Mac's only, off by default, D166), and the terminal's `shell`,
  `terminal_font` and `terminal_font_size` (the account's
  shell, the system's monospace font, 13 points), and `develop`, Show
  Develop menu (off, D289). `Settings::default()`
  is all of those defaults.
- `Settings::to_toml` writes `settings.toml`'s text, version first
  (`SETTINGS_VERSION`, 1 when these tests were written, 5 now); `Settings::from_toml(text, loads_folders)`
  reads it back value by value, giving the settings and the problems
  found, one line each naming its key: a value that can't be used falls
  back to its default alone, and a file that can't be read at all (not
  TOML, no version or an unknown one) gives every default.
- `home_setting(input, loads_folders)` is a Home address as the user
  typed it, checked as the address field checks a typed address
  (`user_address`): empty is the launcher, a valid one is written as the
  field writes it, and any other is refused with the field's reason
  (`Refused`).
- `writable_folder(path)` says whether downloads can be written to a
  folder, or why not.
- `SettingsFile::read(dir, loads_folders)` reads the file in the data
  folder, giving the file, the settings and a notice for the pane when
  something couldn't be read; the file is then left as it is, and set
  aside (`settings.toml.damaged-<stamp>`) only when the first change is
  written over it. `SettingsFile::save` writes a change atomically
  (`Saved`), and writes nothing when nothing changed.
- `home_address(home)` is what home is, from the setting.
- `Ui::settings` holds them; `Ui::start_with` takes the settings read at
  launch, and `Ui::set_settings` a change, after which a new default zoom
  applies to new pages only: a page that exists keeps the level it is at.
- `settings_size` is the Settings window's size (D198, a window since
  the Human's ruling of 2026-11-25; its tabs, 2026-12-05), its page's
  tabs hold their groups, and `closes_settings` which keys close it, on
  each system.
- `parse_settings` reads the Settings window's messages
  (`SettingsMessage`).

`settings_folder` makes an empty folder of its own for a test, as
`folder` does for the navigator's.

```rust
fn settings_folder(tag: &str) -> std::path::PathBuf {
    let dir = std::env::temp_dir().join(format!("mako-settings-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}
```

### The defaults and the file's text

With no file every setting is its default: home is the launcher, the
system's Downloads folder, actual size, Option as Option, the account's
shell, the system's monospace font at 13 points, the Develop menu off.
The text written holds
the version first, then every setting, and reads back as what was
written, with nothing to report. This fails if a default is other than
D180's, W1's and D289's, the version isn't first, or a value doesn't survive
being written and read.

```rust
#[test]
fn the_settings_default_and_survive_their_file() {
    let d = Settings::default();
    assert_eq!(d.home, "");
    assert_eq!(d.downloads, None);
    assert_eq!(d.zoom, DEFAULT_ZOOM);
    assert!(!d.option_as_meta, "off by default (D166)");
    assert_eq!(d.appearance, Appearance::System, "the system's by default (M6 T34)");
    assert_eq!(d.trust_at_launch, TrustAtLaunch::AsQuit, "as it was at quit (D227)");
    assert_eq!((d.shell.as_str(), d.terminal_font.as_str(), d.terminal_font_size), ("", "", 13), "the account's shell, the system's monospace font at 13 points");
    assert!(!d.develop, "the Develop menu off by default (D289)");
    assert_eq!(SETTINGS_VERSION, 5);
    let text = d.to_toml();
    assert!(text.starts_with("version = 5\n"), "{text}");
    assert!(text.contains("\ndevelop = false\n"), "{text}");
    assert!(text.contains("trust-at-launch = \"as-quit\""), "{text}");
    assert_eq!(Settings::from_toml(&text, false), (d.clone(), vec![]));

    let somewhere = settings_folder("somewhere else");
    let set = Settings {
        home: "https://example.com/".into(),
        downloads: Some(somewhere.clone()),
        zoom: 1.25,
        appearance: Appearance::Dark,
        option_as_meta: true,
        shell: "/bin/zsh".into(),
        terminal_font: "DejaVu Sans Mono".into(),
        terminal_font_size: 18,
        develop: true,
        trust: TrustLinks {
            blocking: Link::Looser,
            site_data: Link::Safer,
            history: Link::Follows,
            address_passwords: Link::Looser,
        },
        trust_at_launch: TrustAtLaunch::AlwaysUntrusted,
        ask: vec![],
    };
    let text = set.to_toml();
    for key in ["home", "downloads", "zoom", "appearance", "option-as-meta", "shell", "terminal-font", "terminal-font-size", "develop"] {
        assert!(text.lines().any(|l| l.starts_with(&format!("{key} = "))), "{key} in\n{text}");
    }
    let (read, problems) = Settings::from_toml(&text, false);
    assert_eq!(problems, Vec::<String>::new());
    assert_eq!(read.home, set.home);
    assert_eq!(read.zoom, set.zoom);
    assert_eq!(read.downloads, set.downloads);
    assert!(read.option_as_meta);
    assert_eq!(read.appearance, set.appearance);
    assert_eq!(read.trust, set.trust);
    assert_eq!(read.trust_at_launch, TrustAtLaunch::AlwaysUntrusted);
    assert_eq!((read.shell.as_str(), read.terminal_font.as_str(), read.terminal_font_size), ("/bin/zsh", "DejaVu Sans Mono", 18));
    assert!(read.develop, "Show Develop menu survives");
    assert_eq!(read, set, "every setting survives");
    let _ = std::fs::remove_dir_all(&somewhere);
}
```

### The appearance

The appearance (M6 T34) is one of three, written in the file as
`appearance = "system"`, `"light"` or `"dark"`, and each survives the
file; `dark` gives the light or dark it means, the system's own for
"system". A file from before the setting reads as following the system,
with nothing reported, so the version stays 1; a value that isn't one of
the three falls back to the system's alone, reported by its key, the
other settings kept. This fails if an old file costs the user a setting
or reports damage, a bad value is kept or costs another setting, or a
value doesn't survive being written and read.

```rust
#[test]
fn the_appearance_survives_its_file_and_an_old_file_follows_the_system() {
    for (appearance, word, dark_on_light, dark_on_dark) in [
        (Appearance::System, "system", false, true),
        (Appearance::Light, "light", false, false),
        (Appearance::Dark, "dark", true, true),
    ] {
        assert_eq!((appearance.dark(false), appearance.dark(true)), (dark_on_light, dark_on_dark), "{appearance:?}");
        let set = Settings { appearance, ..Settings::default() };
        let text = set.to_toml();
        assert!(text.lines().any(|l| l == format!("appearance = \"{word}\"")), "{text}");
        assert_eq!(Settings::from_toml(&text, false), (set, vec![]), "{word} read back");
    }
    let before = "version = 1\nhome = \"\"\ndownloads = \"\"\nzoom = 1.25\noption-as-meta = true\n\n[trust]\nhistory = \"always-safer\"\n";
    let (s, problems) = Settings::from_toml(before, false);
    assert_eq!(problems, Vec::<String>::new(), "a file from before the appearance is no damage");
    assert_eq!((s.appearance, s.zoom, s.option_as_meta), (Appearance::System, 1.25, true));
    for bad in ["\"Dark\"", "\"auto\"", "true", "1"] {
        let text = format!("version = 1\nzoom = 1.5\nappearance = {bad}\n");
        let (s, problems) = Settings::from_toml(&text, false);
        assert_eq!((s.appearance, s.zoom), (Appearance::System, 1.5), "{bad}: the system's, the zoom kept");
        assert_eq!(problems.len(), 1, "{bad}: {problems:?}");
        assert!(problems[0].starts_with("appearance (") && problems[0].contains("isn't system, light or dark"), "{problems:?}");
    }
}
```

Saved and read again through `SettingsFile`, an appearance chosen is
what the next launch starts with, and an old file read at launch is no
damage. This fails if the appearance is lost over a relaunch.

```rust
#[test]
fn the_appearance_is_kept_over_a_relaunch() {
    let dir = settings_folder("appearance");
    std::fs::write(dir.join("settings.toml"), "version = 1\nzoom = 1.5\n").unwrap();
    let (mut file, s, notice) = SettingsFile::read(&dir, false);
    assert_eq!((notice, s.appearance), (None, Appearance::System), "an old file is no damage");
    assert!(matches!(file.save(&Settings { appearance: Appearance::Light, ..s }), Saved::Written));
    let (_, again, notice) = SettingsFile::read(&dir, false);
    assert_eq!((notice, again.appearance, again.zoom), (None, Appearance::Light, 1.5));
    let _ = std::fs::remove_dir_all(&dir);
}
```

At launch (D227) is `as-quit` by default and `always-untrusted` when set,
each written and read back. A file that doesn't say is the default, with
nothing reported, and the other settings kept. A value that isn't one of
the two falls back to the default alone, reported by its key. `at_launch`
is untrusted when the setting says always, and the kept switch otherwise.

```rust
#[test]
fn trust_at_launch_is_kept_and_a_bad_value_falls_back_alone() {
    assert!(TrustAtLaunch::AsQuit.at_launch(true) && !TrustAtLaunch::AsQuit.at_launch(false));
    assert!(!TrustAtLaunch::AlwaysUntrusted.at_launch(true));
    let set = Settings { trust_at_launch: TrustAtLaunch::AlwaysUntrusted, ..Settings::default() };
    let text = set.to_toml();
    assert!(text.contains("trust-at-launch = \"always-untrusted\""), "{text}");
    assert!(!text.contains("[trust-at-launch]"), "a top-level key, not a table");
    assert_eq!(Settings::from_toml(&text, false), (set, vec![]));
    let old = "version = 1\nzoom = 1.5\n";
    let (s, problems) = Settings::from_toml(old, false);
    assert_eq!(problems, Vec::<String>::new(), "a missing key is the default, unreported");
    assert_eq!((s.trust_at_launch, s.zoom), (TrustAtLaunch::AsQuit, 1.5));
    for bad in ["\"always\"", "true", "1"] {
        let text = format!("version = 1\nzoom = 1.5\ntrust-at-launch = {bad}\n");
        let (s, problems) = Settings::from_toml(&text, false);
        assert_eq!((s.trust_at_launch, s.zoom), (TrustAtLaunch::AsQuit, 1.5), "{bad}");
        assert_eq!(problems.len(), 1, "{bad}: {problems:?}");
        assert!(problems[0].starts_with("trust-at-launch ("), "{problems:?}");
    }
}
```

### The trust switch's members

Each member of the trust switch (`Member`: blocking, site data,
history, passwords in addresses) takes its looser form while trusted and its safer one while
untrusted when it follows the switch (the default), and the one form it
is fixed at otherwise, whatever the switch (`Link`, `TrustLinks::looser`).
This fails if a fixed member follows the switch, a following one
doesn't, or a member answers for another.

```rust
#[test]
fn each_member_takes_the_form_its_setting_gives_for_each_side_of_the_switch() {
    assert_eq!(MEMBERS, [Member::Blocking, Member::SiteData, Member::History, Member::AddressPasswords]);
    assert_eq!(
        TrustLinks::default(),
        TrustLinks { blocking: Link::Follows, site_data: Link::Follows, history: Link::Follows, address_passwords: Link::Follows }
    );
    for member in MEMBERS {
        for (link, untrusted, trusted) in [(Link::Follows, false, true), (Link::Safer, false, false), (Link::Looser, true, true)] {
            let links = TrustLinks::default().with(member, link);
            assert_eq!(links.get(member), link);
            assert_eq!(links.looser(member, false), untrusted, "{member:?} {link:?}, untrusted");
            assert_eq!(links.looser(member, true), trusted, "{member:?} {link:?}, trusted");
            for other in MEMBERS.into_iter().filter(|&o| o != member) {
                assert_eq!(links.get(other), Link::Follows, "{member:?} set leaves {other:?}");
                assert!(!links.looser(other, false) && links.looser(other, true));
            }
        }
    }
    let keys: Vec<_> = MEMBERS.into_iter().map(Member::key).collect();
    assert_eq!(keys, ["blocking", "site-data", "history", "address-passwords"]);
}
```

Blocking and site data are each given to a web page's view as it is
made, so main ends every web page when a change of the settings changes
the form a view made now would take, with the switch as it is
(`views_differ`), and only then; the history and passwords in addresses
apply live, so a change of either alone never does, and nor does blocking's while no lists are
installed (no view has any to take or lose). This fails if a change that alters a living
view's form leaves the pages, or one that alters nothing ends them.

```rust
#[test]
fn only_a_change_a_view_made_now_would_feel_ends_the_pages() {
    let d = TrustLinks::default();
    for trusted in [false, true] {
        for link in [Link::Follows, Link::Safer, Link::Looser] {
            assert!(!d.views_differ(&d.with(Member::History, link), trusted, true), "the history never ends pages");
            assert!(!d.views_differ(&d.with(Member::AddressPasswords, link), trusted, true), "nor do passwords in addresses");
        }
        for member in [Member::Blocking, Member::SiteData] {
            assert!(!d.views_differ(&d.with(member, Link::Follows), trusted, true));
            // Untrusted, following is safer: fixing it safer changes nothing, looser does.
            assert_eq!(d.views_differ(&d.with(member, Link::Safer), trusted, true), trusted, "{member:?} safer, trusted {trusted}");
            assert_eq!(d.views_differ(&d.with(member, Link::Looser), trusted, true), !trusted, "{member:?} looser, trusted {trusted}");
        }
    }
    let fixed = d.with(Member::SiteData, Link::Looser);
    assert!(fixed.views_differ(&d, false, true) && !fixed.views_differ(&d, true, true), "back to following");
    for trusted in [false, true] {
        for link in [Link::Safer, Link::Looser] {
            assert!(!d.views_differ(&d.with(Member::Blocking, link), trusted, false), "no lists: blocking changes nothing");
        }
        assert!(d.views_differ(&d.with(Member::SiteData, Link::Safer), true, false), "site data still does");
    }
}
```

In the file the members are a table, `[trust]`, one line each by its
key, valued `follow-trust`, `always-safer` or `always-looser`, written
whether or not they are at the default. A file from before the members
(none of them, or no table) reads with every member following the
switch and nothing reported, so the version stays 1; a member's value
that isn't one of the three falls back to following alone, reported as
`trust.<key>`; a key that isn't a member, and `trust` that isn't a
table, are reported and change nothing. This fails if an old file costs
the user a setting or reports damage, a bad value is kept, or a fixed
member doesn't survive the file.

```rust
#[test]
fn the_members_settings_survive_the_file_and_an_old_file_follows_the_switch() {
    let text = Settings::default().to_toml();
    assert!(text.contains("\n[trust]\n"), "{text}");
    for key in ["blocking", "site-data", "history"] {
        assert!(text.contains(&format!("\n{key} = \"follow-trust\"\n")), "{key} in\n{text}");
    }
    for (link, word) in [(Link::Safer, "always-safer"), (Link::Looser, "always-looser"), (Link::Follows, "follow-trust")] {
        for member in MEMBERS {
            let set = Settings { trust: TrustLinks::default().with(member, link), ..Settings::default() };
            let text = set.to_toml();
            assert!(text.contains(&format!("{} = \"{word}\"", member.key())), "{text}");
            assert_eq!(Settings::from_toml(&text, false), (set, vec![]));
        }
    }

    let old = "version = 1\nhome = \"\"\ndownloads = \"\"\nzoom = 1.0\noption-as-meta = false\n";
    assert_eq!(Settings::from_toml(old, false), (Settings::default(), vec![]), "a file from before the members");

    let partial = "version = 1\n[trust]\nhistory = \"always-safer\"\n";
    let (s, problems) = Settings::from_toml(partial, false);
    assert_eq!(problems, Vec::<String>::new());
    assert_eq!(s.trust, TrustLinks::default().with(Member::History, Link::Safer), "a member missing follows");

    let bad = "version = 1\nzoom = 1.5\n[trust]\nblocking = \"never\"\nsite-data = \"always-looser\"\nhistory = 3\npasswords = \"follow-trust\"\n";
    let (s, problems) = Settings::from_toml(bad, false);
    assert_eq!(s.zoom, 1.5, "the others are kept");
    assert_eq!(s.trust, TrustLinks::default().with(Member::SiteData, Link::Looser));
    assert_eq!(problems.len(), 3, "{problems:?}");
    for (problem, key) in problems.iter().zip(["trust.blocking", "trust.history", "trust.passwords"]) {
        assert!(problem.starts_with(key), "{problems:?}");
    }

    let (s, problems) = Settings::from_toml("version = 1\ntrust = \"always-looser\"\nzoom = 1.5\n", false);
    assert_eq!((s.trust, s.zoom), (TrustLinks::default(), 1.5));
    assert_eq!(problems.len(), 1, "{problems:?}");
    assert!(problems[0].starts_with("trust ("), "{problems:?}");
}
```

Saved and read again through `SettingsFile`, a fixed member is what the
next launch starts with; an old file read at launch is no damage, and a
change of a member writes the table beside its other settings, kept as
they were. This fails if a member's setting is lost over a relaunch, or
an old file is set aside.

```rust
#[test]
fn a_members_setting_is_kept_over_a_relaunch() {
    let dir = settings_folder("trust");
    std::fs::write(dir.join("settings.toml"), "version = 1\nzoom = 1.5\n").unwrap();
    let (mut file, s, notice) = SettingsFile::read(&dir, false);
    assert_eq!((notice, s.trust), (None, TrustLinks::default()), "an old file is no damage");
    let set = Settings { trust: s.trust.with(Member::SiteData, Link::Safer), ..s };
    assert!(matches!(file.save(&set), Saved::Written));
    let (_, again, notice) = SettingsFile::read(&dir, false);
    assert_eq!(notice, None);
    assert_eq!((again.zoom, again.trust), (1.5, TrustLinks::default().with(Member::SiteData, Link::Safer)));
    let names: Vec<_> = std::fs::read_dir(&dir).unwrap().flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect();
    assert!(!names.iter().any(|n| n.contains("damaged")), "{names:?}");
    let _ = std::fs::remove_dir_all(&dir);
}
```

### A value that can't be used falls back alone

Each value that can't be used (of the wrong type, a home that isn't an
address, a downloads folder that isn't one, a zoom that isn't one of the
steps) falls back to its default, and only it: the others are kept as
read, and the problem names its key. A downloads folder that is there is
checked as Choose… checks one (`downloads_choice`): one that can't be
written to falls back to the system's, with a notice, as any other bad
value (review round 1). One that isn't there is no bad value (below). A key the format doesn't have is
reported too, and changes nothing. An integer zoom is a level (1 is
1.0), and a home address is kept as the field writes it. This fails if
one bad value takes the others with it, a bad value is kept, or a
problem goes unreported.

```rust
#[test]
fn each_damaged_value_falls_back_to_its_default_alone() {
    let good = "version = 1\nhome = \"example.com\"\ndownloads = \"\"\nzoom = 1.5\noption-as-meta = true\ndevelop = true\n";
    let (s, problems) = Settings::from_toml(good, false);
    assert_eq!(problems, Vec::<String>::new());
    assert_eq!(s.home, "https://example.com/", "kept as the address field writes it");
    assert_eq!(s.zoom, 1.5);
    assert!(s.option_as_meta && s.develop);

    let cases: [(&str, &str, &str); 12] = [
        ("home", "home = 7", "home"),
        ("home", "home = \"hello\"", "home"),
        ("home", "home = \"javascript:alert(1)\"", "home"),
        ("downloads", "downloads = \"relative/folder\"", "downloads"),
        ("downloads", "downloads = 5", "downloads"),
        ("downloads", "downloads = \"/etc/hosts\"", "downloads"),
        ("zoom", "zoom = 1.3", "zoom"),
        ("zoom", "zoom = \"1.0\"", "zoom"),
        ("option-as-meta", "option-as-meta = \"yes\"", "option-as-meta"),
        ("develop", "develop = 1", "develop (not true or false)"),
        ("develop", "develop = \"on\"", "develop (not true or false)"),
        ("colour", "colour = \"dark\"", "colour"),
    ];
    for (key, line, named) in cases {
        let text: String = good
            .lines()
            .map(|l| if l.starts_with(&format!("{key} = ")) { line.to_string() } else { l.to_string() })
            .chain((key == "colour").then(|| line.to_string()))
            .map(|l| l + "\n")
            .collect();
        let (s, problems) = Settings::from_toml(&text, false);
        assert_eq!(problems.len(), 1, "{line}: {problems:?}");
        assert!(problems[0].starts_with(named), "{line}: {problems:?}");
        let d = Settings::default();
        assert_eq!(s.home, if key == "home" { d.home.clone() } else { "https://example.com/".to_string() }, "{line}");
        assert_eq!(s.zoom, if key == "zoom" { d.zoom } else { 1.5 }, "{line}");
        assert_eq!(s.option_as_meta, key != "option-as-meta", "{line}");
        assert_eq!(s.develop, key != "develop", "{line}: a bad one is off, its default");
        assert_eq!(s.downloads, None, "{line}");
    }

    let (s, problems) = Settings::from_toml("version = 1\nzoom = 2\n", false);
    assert_eq!((s.zoom, problems), (2.0, vec![]), "an integer level; missing keys are their defaults, unreported");
}
```

The terminal's settings are read each on its own too: a
Shell that isn't a full path or isn't text, a Font that isn't text or
holds a control character, and a Font size that isn't a whole number
from 9 to 32 each falls back to its default alone, reported by its key,
the other two and the zoom kept. A Shell that is a full path with
nothing there is no bad value here: it is kept, and checked as a
terminal starts. This fails if a bad terminal setting is kept, costs
another setting, or goes unreported, or the sizes' bounds or default
move.

```rust
#[test]
fn each_terminal_setting_falls_back_to_its_default_alone() {
    let good = Settings {
        zoom: 1.5,
        shell: "/no/such/shell".into(),
        terminal_font: "Liberation Mono".into(),
        terminal_font_size: 20,
        ..Settings::default()
    };
    let text = good.to_toml();
    assert_eq!(Settings::from_toml(&text, false), (good.clone(), vec![]), "a shell not there is kept: it is checked as a terminal starts");
    let cases: [(&str, &str); 12] = [
        ("shell", "shell = \"bin/zsh\""),
        ("shell", "shell = \"/bin/zsh\\n-l\""),
        ("shell", "shell = \"zsh\""),
        ("shell", "shell = 7"),
        ("shell", "shell = [\"/bin/zsh\", \"-l\"]"),
        ("terminal-font", "terminal-font = 12"),
        ("terminal-font", "terminal-font = \"Mono\\nspace\""),
        ("terminal-font-size", "terminal-font-size = 8"),
        ("terminal-font-size", "terminal-font-size = 33"),
        ("terminal-font-size", "terminal-font-size = 13.5"),
        ("terminal-font-size", "terminal-font-size = \"13\""),
        ("terminal-font-size", "terminal-font-size = -13"),
    ];
    for (key, line) in cases {
        let text: String = text.lines().map(|l| if l.starts_with(&format!("{key} = ")) { line } else { l }).map(|l| format!("{l}\n")).collect();
        assert!(text.contains(line), "control: {line} is in the file\n{text}");
        let (s, problems) = Settings::from_toml(&text, false);
        assert_eq!(problems.len(), 1, "{line}: {problems:?}");
        assert!(problems[0].starts_with(&format!("{key} (")), "{line}: {problems:?}");
        let d = Settings::default();
        assert_eq!(s.shell, if key == "shell" { d.shell.clone() } else { good.shell.clone() }, "{line}");
        assert_eq!(s.terminal_font, if key == "terminal-font" { d.terminal_font.clone() } else { good.terminal_font.clone() }, "{line}");
        assert_eq!(s.terminal_font_size, if key == "terminal-font-size" { d.terminal_font_size } else { 20 }, "{line}");
        assert_eq!(s.zoom, 1.5, "{line}: the other settings kept");
    }
    for (size, ok) in [(8, false), (9, true), (13, true), (32, true), (33, false)] {
        assert_eq!(font_size_step(size), ok.then_some(size), "{size}");
    }
    assert_eq!(*TERMINAL_FONT_SIZES.start(), 9);
    assert_eq!(*TERMINAL_FONT_SIZES.end(), 32);
    assert_eq!(DEFAULT_TERMINAL_FONT_SIZE, 13, "as the terminal's page drew it before the setting");
}
```

A Shell is a full path, kept whole with its spaces (at its ends too,
untrimmed), with no control character (a tab alone is refused, not
taken for blank), and blank for the account's shell; a Font is one line of text no longer than
`MAX_FONT_FAMILY`, blank for the system's monospace font, quotes and
all (the page escapes them). The Settings window's list is the
installed families each once, in alphabetical order whatever the case,
none blank or unusable. This fails if a relative path or a bare name is
taken as a Shell, a space splits one, a family's name with a control
character is kept, or the list repeats, drops or misorders a family.

```rust
#[test]
fn a_shell_is_a_full_path_and_a_font_one_line_of_text() {
    assert_eq!(shell_setting("  "), Ok(String::new()), "blank: the account's shell");
    assert_eq!(shell_setting("/bin/zsh"), Ok("/bin/zsh".to_string()));
    assert_eq!(shell_setting("/Users/a b/fish "), Ok("/Users/a b/fish ".to_string()), "kept whole: spaces are part of the path");
    for bad in ["zsh", "bin/zsh", "./zsh", "~/bin/fish", " /bin/zsh"] {
        assert_eq!(shell_setting(bad), Err("not a full path".to_string()), "{bad}");
    }
    for bad in ["/bin/zsh\n", "/bin/\tzsh", "/bin/zsh\u{7f}", "\t", " \n "] {
        assert_eq!(shell_setting(bad), Err("a path with a control character, which Mako refuses in a Shell".to_string()), "{bad:?}: refused, not blank");
    }
    assert_eq!(font_family_setting(" "), Ok(String::new()), "blank: the system's monospace");
    assert_eq!(font_family_setting("Fira \"Code\""), Ok("Fira \"Code\"".to_string()), "quotes are the page's to escape");
    assert!(font_family_setting("a\tb").is_err() && font_family_setting("a\u{7f}").is_err());
    assert!(font_family_setting(&"m".repeat(MAX_FONT_FAMILY)).is_ok() && font_family_setting(&"m".repeat(MAX_FONT_FAMILY + 1)).is_err());
    let listed = font_families(["mono".to_string(), "DejaVu Sans Mono".into(), "Anonymous Pro".into(), "DejaVu Sans Mono".into(), "".into(), "a\nb".into()]);
    assert_eq!(listed, ["Anonymous Pro", "DejaVu Sans Mono", "mono"], "each once, alphabetical whatever the case, none blank or unusable");
}
```

### A file that can't be read at all

A file that isn't TOML, has no version, or has a version this browser
doesn't know (one a later browser wrote) gives every default, its values
unread, with the problem reported. This fails if values are taken from a
file whose format isn't known, or the problem isn't reported.

```rust
#[test]
fn a_file_of_no_known_version_gives_every_default() {
    for (text, named) in [
        ("version = 6\nzoom = 1.5\n", "version 6"),
        ("zoom = 1.5\n", "version"),
        ("version = \"1\"\nzoom = 1.5\n", "version"),
        ("zoom = = 1.5\n", ""),
        ("", "version"),
    ] {
        let (s, problems) = Settings::from_toml(text, false);
        assert_eq!(s, Settings::default(), "{text:?}");
        assert_eq!(problems.len(), 1, "{text:?}: {problems:?}");
        assert!(problems[0].contains(named), "{text:?}: {problems:?}");
    }
}
```

### A downloads folder not there at launch is kept

A downloads folder that isn't there at launch (a drive not plugged in)
is still the user's choice (review round 3): it is read with no problem,
so the file isn't damaged, and a change of another setting writes it
back as it was, with no copy set aside. Downloads meanwhile go to the
system's folder, which the Settings window says. This fails if an
unplugged drive costs the user their folder.

```rust
#[test]
fn a_downloads_folder_not_there_at_launch_is_kept() {
    let dir = settings_folder("unplugged");
    let text = "version = 1\ndownloads = \"/media/mako-unplugged-drive/Downloads\"\n";
    std::fs::write(dir.join("settings.toml"), text).unwrap();
    let (mut file, s, notice) = SettingsFile::read(&dir, false);
    assert_eq!(notice, None, "not a damaged value");
    assert_eq!(s.downloads.as_deref(), Some(std::path::Path::new("/media/mako-unplugged-drive/Downloads")));
    assert!(matches!(file.save(&Settings { zoom: 1.5, ..s }), Saved::Written));
    let written = std::fs::read_to_string(dir.join("settings.toml")).unwrap();
    assert!(written.contains("downloads = \"/media/mako-unplugged-drive/Downloads\""), "{written}");
    let names: Vec<_> = std::fs::read_dir(&dir).unwrap().flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect();
    assert!(!names.iter().any(|n| n.contains("damaged")), "no copy set aside: {names:?}");
    let _ = std::fs::remove_dir_all(&dir);
}
```

Only a folder not found is missing (review round 4): a link to a drive
not plugged in, which leads nowhere now, is the same unplugged drive and
kept; a path that can't be a folder at all (through a file, which the
system answers "not a directory") is refused, with its error, as Choose…
would. This fails if a dangling link is taken as damage, or any error
that isn't "not found" is taken for a missing folder.

```rust
#[test]
fn only_a_folder_not_found_is_missing() {
    let dir = settings_folder("links");
    let link = dir.join("downloads-link");
    std::os::unix::fs::symlink("/media/mako-unplugged-drive/Downloads", &link).unwrap();
    let text = format!("version = 1\ndownloads = {:?}\n", link.to_str().unwrap());
    let (s, problems) = Settings::from_toml(&text, false);
    assert_eq!(problems, Vec::<String>::new(), "a dangling link is an unplugged drive");
    assert_eq!(s.downloads.as_deref(), Some(link.as_path()));

    std::fs::write(dir.join("a-file"), b"x").unwrap();
    let through = dir.join("a-file").join("x");
    let text = format!("version = 1\ndownloads = {:?}\n", through.to_str().unwrap());
    let (s, problems) = Settings::from_toml(&text, false);
    assert_eq!(s.downloads, None, "a path through a file isn't kept");
    assert_eq!(problems.len(), 1, "{problems:?}");
    assert!(problems[0].starts_with("downloads"), "{problems:?}");
    let _ = std::fs::remove_dir_all(&dir);
}
```

### Reading and saving the file

No file is every default, with no notice, and the first save writes the
file; saving the same settings again writes nothing; reading it again
gives them back. This fails if a missing file is taken as damaged, or
unchanged settings are written.

```rust
#[test]
fn the_settings_file_is_written_only_on_a_change() {
    let dir = settings_folder("none");
    let (mut file, s, notice) = SettingsFile::read(&dir, false);
    assert_eq!((s.clone(), notice), (Settings::default(), None));
    assert!(!dir.join("settings.toml").exists(), "reading writes nothing");
    assert!(matches!(file.save(&s), Saved::Unchanged), "the defaults, unchanged, aren't written");
    let set = Settings { zoom: 0.9, ..Settings::default() };
    assert!(matches!(file.save(&set), Saved::Written));
    assert_eq!(std::fs::read_to_string(dir.join("settings.toml")).unwrap(), set.to_toml());
    assert!(matches!(file.save(&set), Saved::Unchanged));
    let (_, again, notice) = SettingsFile::read(&dir, false);
    assert_eq!((again, notice), (set, None));
    let left: Vec<_> = std::fs::read_dir(&dir).unwrap().flatten().map(|e| e.file_name()).collect();
    assert_eq!(left, ["settings.toml"], "no temporary file is left");
    let _ = std::fs::remove_dir_all(&dir);
}
```

A damaged file of the current version is left for the user as it is:
read value by value, with a notice naming what couldn't be read, and not
written at launch (an older one is written again at once, its damage set
aside first: below, "The version"). The
first change sets it aside, as the navigator's file is (D31), named
`settings.toml.damaged-<stamp>`, holding the text as it was, and then
writes the settings, the good values read kept. A file of a version this
browser doesn't know is never written over either. This fails if a
damaged file is rewritten at launch, or lost when a setting changes.

```rust
#[test]
fn a_damaged_file_is_left_and_set_aside_at_the_first_change() {
    let dir = settings_folder("damaged");
    let damaged = Settings::default().to_toml().replace("zoom = 1.0", "zoom = 1.3").replace("home = \"\"", "home = \"example.com\"");
    let damaged = damaged.as_str();
    std::fs::write(dir.join("settings.toml"), damaged).unwrap();
    let (mut file, s, notice) = SettingsFile::read(&dir, false);
    assert_eq!(s.home, "https://example.com/", "the good value kept");
    assert_eq!(s.zoom, DEFAULT_ZOOM, "the bad one at its default");
    let notice = notice.expect("a notice for the pane");
    assert!(notice.contains("zoom"), "{notice}");
    assert_eq!(std::fs::read_to_string(dir.join("settings.toml")).unwrap(), damaged, "left as it is");
    assert!(matches!(file.save(&s), Saved::Unchanged), "nothing changed, nothing written");
    assert_eq!(std::fs::read_to_string(dir.join("settings.toml")).unwrap(), damaged);

    let changed = Settings { option_as_meta: true, ..s.clone() };
    assert!(matches!(file.save(&changed), Saved::Written));
    assert_eq!(std::fs::read_to_string(dir.join("settings.toml")).unwrap(), changed.to_toml());
    let kept: Vec<_> = std::fs::read_dir(&dir)
        .unwrap()
        .flatten()
        .filter(|e| e.file_name().to_string_lossy().starts_with("settings.toml.damaged-"))
        .map(|e| std::fs::read_to_string(e.path()).unwrap())
        .collect();
    assert_eq!(kept, [damaged], "set aside, as it was");
    assert!(matches!(file.save(&Settings { zoom: 1.1, ..changed }), Saved::Written));
    let aside = std::fs::read_dir(&dir).unwrap().flatten().filter(|e| e.file_name().to_string_lossy().contains("damaged")).count();
    assert_eq!(aside, 1, "set aside once");

    let later = settings_folder("later");
    std::fs::write(later.join("settings.toml"), "version = 6\nzoom = 1.5\n").unwrap();
    let (mut file, s, notice) = SettingsFile::read(&later, false);
    assert_eq!(s, Settings::default());
    assert!(notice.is_some_and(|n| n.contains("version 6")));
    assert!(matches!(file.save(&Settings { zoom: 2.0, ..s }), Saved::Written));
    let aside: Vec<_> = std::fs::read_dir(&later).unwrap().flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect();
    assert!(aside.iter().any(|n| n.starts_with("settings.toml.damaged-")), "{aside:?}");
    let _ = std::fs::remove_dir_all(&dir);
    let _ = std::fs::remove_dir_all(&later);
}
```

### The Home address

A Home address is checked as an address only (`address_only`, D215), and
refused with that reason, which the settings page shows as the field's
notice would (`Refused::reason`): a word, which the address field would
search, and an address the policy refuses. Empty is the launcher. A
valid one is written as the field writes it, and agrees with
`user_address` because it is an address. What home is follows the
setting: the launcher while it is empty, the address otherwise. This
fails if the setting takes what an address check would refuse, or
refuses what it would take, or if a word saved as Home becomes a search.

```rust
#[test]
fn a_home_address_is_checked_as_a_typed_address() {
    assert_eq!(home_setting("", false), Ok(String::new()));
    assert_eq!(home_setting("  ", false), Ok(String::new()), "blank is the launcher");
    assert_eq!(home_setting("example.com", false), Ok("https://example.com/".to_string()));
    assert_eq!(home_setting("http://localhost:8080/home", false), user_address("http://localhost:8080/home", false, false));
    assert_eq!(home_setting("hello", false), Err(Refused::NotAnAddress));
    assert_eq!(home_setting("hello", false), address_only("hello", false));
    assert!(user_address("hello", false, false).unwrap().starts_with("https://search.brave.com/search?q="));
    for bad in ["javascript:alert(1)", "file:///etc/"] {
        let refused = home_setting(bad, false).expect_err(bad);
        assert_eq!(Err(refused), user_address(bad, false, false), "the field's own answer for {bad}");
    }
    assert_eq!(home_address(""), Home::Launcher);
    assert_eq!(home_address("https://example.com/"), Home::Address("https://example.com/".into()));
}
```

While home is an address, Home has something to do on the launcher too
(it opens the address there), and the menu item and the button follow
(`can_go_home`). This fails if the setting doesn't reach Home.

```rust
#[test]
fn home_follows_the_setting() {
    let mut ui = Ui::new(Navigator::new(), String::new());
    ui.rows.new_launcher();
    assert!(!ui.can_go_home(false), "the launcher is home while home is the launcher");
    ui.set_settings(Settings { home: "https://example.com/".into(), ..Settings::default() });
    assert!(ui.can_go_home(false), "an address as home: Home opens it, even from the launcher");
}
```

### The downloads folder

A folder downloads can be written to is accepted; a file, a folder that
isn't there, and one that can't be written to (Linux's `/proc`, which no
one can write a file in, root included) are refused, with why. This fails
if an unwritable folder is taken, or the check leaves a file behind.

A folder chosen must also be one `settings.toml` can hold, its path
valid UTF-8 (`downloads_choice`), and a folder the chooser gave no local
path for (a network place) is none. This fails if a folder that can't be
written in the file, or written to, is taken.

```rust
#[test]
fn a_chosen_folder_must_be_writable_and_written_as_text() {
    let dir = settings_folder("choice");
    assert_eq!(downloads_choice(&dir), Ok(()));
    #[cfg(target_os = "linux")]
    {
        use std::os::unix::ffi::OsStrExt;
        let odd = dir.join(std::ffi::OsStr::from_bytes(b"caf\xe9"));
        std::fs::create_dir(&odd).unwrap();
        assert_eq!(writable_folder(&odd), Ok(()), "control: writable");
        assert!(downloads_choice(&odd).is_err(), "not UTF-8: can't be kept in settings.toml");
        assert!(downloads_choice(std::path::Path::new("/proc")).is_err());
    }
    let _ = std::fs::remove_dir_all(&dir);
}
```

A navigator file written by hand that holds a page of the kind
`settings` (the settings page that was once shown in a row, D188; the
settings are a panel now, D198) has it left out as it is read, and a row
of it alone with it, in version 5 (a loose row and a section's row; the
section stays, and a row that lost one has its split evened), in version
4 and in the pairs of versions 2 and 3; the file still reads, and the
next save writes it without the page. This
fails if the file is taken as damaged for it, or the page is kept as
anything (a launcher, say).

```rust
#[test]
fn a_hand_written_settings_page_is_read_without_it() {
    let text = r#"version = 4

[[row]]
id = "e2"
folder = ""

[[row.page]]
id = "e1"
title = ""
url = "https://a.example/"
kind = "page"

[[row.page]]
id = "e3"
title = ""
url = ""
kind = "settings"

[[row]]
id = "e5"
folder = ""

[[row.page]]
id = "e4"
title = ""
url = ""
kind = "settings"
"#;
    let n = Navigator::from_toml(text).expect("reads");
    assert_eq!(n.rows().len(), 1, "the row of the settings page alone is left out");
    let ids: Vec<&str> = n.rows()[0].pages.iter().map(|p| p.id.as_str()).collect();
    assert_eq!(ids, ["e1"]);
    assert!(!n.to_toml().contains("settings"), "the next save writes it without the page");
    let pairs = r#"version = 3

[[row]]
id = "e2"
folder = ""

[row.left]
id = "e1"
title = ""
url = ""
kind = "settings"

[row.right]
id = "e3"
title = ""
url = ""
kind = "terminal"
"#;
    let n = Navigator::from_toml(pairs).expect("version 3 reads");
    let pages: Vec<(&str, Kind)> = n.rows().iter().flat_map(|r| &r.pages).map(|p| (p.id.as_str(), p.kind)).collect();
    assert_eq!(pages, [("e3", Kind::Terminal)], "left out of a pair, the other page kept");
    let five = r#"version = 5

[[item]]
kind = "row"
id = "e2"
dividers = [0.3, 0.6]

[[item.page]]
id = "e1"
title = ""
url = "https://a.example/"
kind = "page"

[[item.page]]
id = "e3"
title = ""
url = ""
kind = "settings"

[[item.page]]
id = "e7"
title = ""
url = ""
kind = "terminal"

[[item]]
kind = "section"
id = "e4"
name = "Work"

[[item.row]]
id = "e6"

[[item.row.page]]
id = "e5"
title = ""
url = ""
kind = "settings"
"#;
    let n = Navigator::from_toml(five).expect("version 5 reads");
    let shape: Vec<(&str, Vec<&str>)> =
        n.rows().iter().map(|r| (r.id.as_str(), r.pages.iter().map(|p| p.id.as_str()).collect())).collect();
    assert_eq!(shape, [("e2", vec!["e1", "e7"])], "the section's row of the settings page alone goes");
    assert!(n.rows()[0].dividers.is_empty(), "the row that lost a page has its split evened");
    let saved = n.to_toml();
    assert!(saved.contains("name = \"Work\"") && !saved.contains("settings"), "the section stays; no settings page: {saved}");
}
```

```rust
#[test]
fn only_a_writable_folder_takes_downloads() {
    let dir = settings_folder("writable");
    assert_eq!(writable_folder(&dir), Ok(()));
    assert_eq!(std::fs::read_dir(&dir).unwrap().count(), 0, "the check leaves nothing");
    std::fs::write(dir.join("a-file"), b"x").unwrap();
    assert!(writable_folder(&dir.join("a-file")).is_err());
    assert!(writable_folder(&dir.join("missing")).is_err());
    #[cfg(target_os = "linux")]
    assert!(writable_folder(std::path::Path::new("/proc")).is_err());
    let _ = std::fs::remove_dir_all(&dir);
}
```

### The default zoom

A new default zoom applies to new pages, and pages that exist keep their
own level: one zoomed keeps its zoom, and one at the old default stays
at it. A page made after the change starts at the new default, and Actual
Size goes to it. At launch the settings read are taken as they are, with
nothing kept at a level from before. This fails if a change of the
default moves a page already open, or a new page doesn't get it.

```rust
#[test]
fn a_new_default_zoom_applies_to_new_pages_only() {
    let mut ui = Ui::new(three(), String::new());
    ui.start_with(Settings { zoom: 1.25, ..Settings::default() });
    assert_eq!(ui.zoom_of("a1"), 1.25, "at launch every page starts at the default read");
    assert_eq!(ui.zoom("a2", Command::ZoomIn), Some(1.5));
    ui.set_settings(Settings { zoom: 0.8, ..ui.settings.clone() });
    assert_eq!(ui.settings.zoom, 0.8);
    assert_eq!(ui.zoom_of("a1"), 1.25, "an open page at the old default keeps it");
    assert_eq!(ui.zoom_of("a2"), 1.5, "a zoomed page keeps its zoom");
    let new = ui.rows.typed("https://new.example/");
    assert_eq!(ui.zoom_of(&new), 0.8, "a new page starts at the new default");
    assert_eq!(ui.zoom("a1", Command::ActualSize), Some(0.8), "Actual Size is the new default");
}
```

### The Settings window

The Settings window (D198, a window of its own since the Human's ruling
of 2026-11-25) is `SETTINGS_WIDTH` wide, with no heading of its own
(its title bar has it), and as tall as its row of tabs
(`SETTINGS_TABS`) and the taller of its two panels (the Human,
2026-12-05), so choosing a tab never resizes it. A panel is
`SETTINGS_PADDING` above and below its groups, each group a
`SETTINGS_HEADING` for its label and its rows. General's panel is
General's four rows, then Terminal's heading, its Shell and Font rows,
and on the Mac Option as Meta's row too, then Develop's heading and its
one row; Trust's is the Trust group, a
row for its note, one for At launch and one for each member, and Block
lists' heading and row. General's is measured with Terminal shown,
which it is only while Show Develop menu is on (D289), so turning that
on never resizes the window (D242); so measured it is the taller on
both systems, by Option as Meta's row more on the Mac. It is no panel of
the main window: the layout gives it no place, and the panels closing
(`close_panels`) or the popup opening leave the panels' rule as it
was, one panel at a time. This fails if the window is shorter
than either panel or taller than the taller, if its size isn't the
page's CSS numbers, or a panel's place is given to it.

```rust
#[test]
fn the_settings_window_is_as_big_as_its_taller_tab() {
    let panel = |groups: u32, rows: u32| SETTINGS_PADDING + groups * SETTINGS_HEADING + rows * SETTINGS_ROW + SETTINGS_PADDING;
    let general = |mac: u32| panel(3, 4 + 2 + mac + 1);
    let trust = panel(2, 2 + MEMBERS.len() as u32) + SETTINGS_LISTS_ROW;
    assert_eq!(trust, panel(2, 6) + SETTINGS_LISTS_ROW, "Trust's note, At launch and its four members, then the lists");
    assert!(general(1) > general(0) && general(0) > trust, "General's, Terminal shown, is the taller, on both systems");
    assert!(panel(2, 4 + 1 + 1) < trust, "General's, Terminal hidden, is shorter than Trust's: the window is sized for it shown");
    for system in [System::Linux, System::Mac] {
        let (width, height) = settings_size(system);
        let mac = u32::from(system == System::Mac);
        assert_eq!(width, SETTINGS_WIDTH);
        assert_eq!(height, SETTINGS_TABS + general(mac), "{system:?}: the tabs and the taller panel");
        assert!(height >= SETTINGS_TABS + trust, "{system:?}: Trust fits too");
    }
    assert_eq!(settings_size(System::Linux), (400, 446), "the page's CSS has these numbers");
    assert_eq!(settings_size(System::Mac), (400, 490), "Option as Meta's row more");
    assert_eq!(SETTINGS_TABS, 8 + 2 + 26 + 2, "the CSS's tab row: 8 above, a 26-high tab in 2 around it");

    let mut ui = sample_ui();
    assert!(ui.open_popup(Popup::Shortcuts));
    assert!(ui.close_panels() && !ui.close_panels());
}
```

The window opens first in the middle of the browser's window's outer
frame, wherever that is, a screen left of the primary (a negative
corner) included; then where it last was. All in logical pixels, so a
second screen at another scale puts it where its numbers say. Either
place is put on a screen there is: a remembered place on a screen since
unplugged comes onto the primary, and the middle of a browser window
mostly off its screen comes back inside it; a browser window smaller
than it puts it a little left of and above the browser's. With no
screens known it is left where it is. This fails if it is put anywhere
but the middle the first time, or a remembered place is lost, or it can
end off every screen.

```rust
#[test]
fn the_settings_window_opens_over_the_browsers_then_where_it_was() {
    let screens = [Frame { x: 0, y: 0, width: 1920, height: 1080 }, Frame { x: -1600, y: 0, width: 1600, height: 900 }];
    let at = |f: Frame| (f.x, f.y, f.width, f.height);
    let main = Frame { x: 100, y: 50, width: 1200, height: 800 };
    assert_eq!(at(settings_frame(None, main, (400, 232), &screens)), (500, 334, 400, 232), "the middle, outer on outer");
    let left = Frame { x: -1500, y: 20, width: 600, height: 320 };
    assert_eq!(at(settings_frame(None, left, (400, 248), &screens)), (-1400, 56, 400, 248), "on the left screen");
    let small = Frame { x: 400, y: 300, width: 300, height: 100 };
    assert_eq!(at(settings_frame(None, small, (400, 204), &screens)), (350, 248, 400, 204), "a smaller window: the middles meet");
    let kept = Frame { x: 60, y: 70, width: 1, height: 1 };
    assert_eq!(at(settings_frame(Some(kept), main, (400, 204), &screens)), (60, 70, 400, 204), "where it was, at its size");
    let gone = Frame { x: 5000, y: 100, width: 400, height: 204 };
    assert_eq!(at(settings_frame(Some(gone), main, (400, 204), &screens)), (1520, 100, 400, 204), "a screen unplugged: onto the primary");
    let off = Frame { x: 1800, y: 1000, width: 1200, height: 800 };
    let f = settings_frame(None, off, (400, 204), &screens);
    assert!(f.x + 400 <= 1920 && f.y + 204 <= 1080, "the middle of a window off its screen, brought onto it: {f:?}");
    let far = Frame { x: i32::MAX, y: i32::MIN, width: u32::MAX, height: 0 };
    assert_eq!(at(settings_frame(None, far, (400, 204), &[])), (i32::MAX, i32::MIN, 400, 204), "no overflow, no screens: as it is");
}
```

Which window has the keyboard for a command is Settings' and its
chooser's (`KeyWindows`), driven here as the Mac's would come. The
browser's window is not one of them. Settings opened: Settings becomes
key. Its chooser's sheet: Settings resigns, the chooser is up, and
Settings still has the keyboard; the answer ends it. The browser's
print sheet, or the About panel, or another app: Settings doesn't
become key, so the keyboard is nowhere of Settings'. In each
state the commands route as the Mac's windows take them: with Settings
key, Close row closes it, Settings… is Settings', and every other
command acts on the browser's window, brought to the front; with the
chooser up, Close row does nothing (no Settings hidden under a sheet);
anywhere else, and with Settings closed, every
command acts as ever. On Linux every command acts as ever too, the
browser's Close row included: while the chooser is up it still closes a
lane. A close of the Settings window while the chooser is up is ignored
(`settings_window_close`, which `close_settings` returns on), and with
the chooser down that close closes the window. Close row is judged as the command, never by its
key: Stop (plain Escape on Linux) is just another command. And Close
row's item is enabled while the Settings window is key, though the
browser's window shows nothing (its greyed state); with the browser's
window key it is greyed as ever. This fails if ⌘W can close a row while
Settings or its sheet is key, can hide Settings while its sheet is up or
while the print sheet, the About panel or another app has the keyboard,
if Linux's Close row does nothing while the chooser is up, if another
command is taken for a close, or if a command acting on the
browser's window leaves Settings in front.

```rust
#[test]
fn commands_go_where_the_key_window_says_while_settings_is_open() {
    use SettingsRoute as R;
    let route = |keys: KeyWindows, command| settings_route(System::Mac, command, true, keys);
    let mut keys = KeyWindows::default();
    assert_eq!(route(keys, Command::CloseRow), R::Act { to_front: false }, "the browser's window key: its row");

    keys.apply(KeyEvent::Settings(true));
    assert!(keys.settings_key());
    assert_eq!(route(keys, Command::CloseRow), R::CloseSettings, "Settings key: ⌘W closes it");
    assert_eq!(route(keys, Command::Settings), R::Act { to_front: false }, "Settings… is Settings'");
    for command in Command::ALL.into_iter().filter(|c| !matches!(c, Command::CloseRow | Command::Settings)) {
        assert_eq!(route(keys, command), R::Act { to_front: true }, "{command:?}: the browser's, in front");
        assert_eq!(settings_route(System::Mac, command, false, keys), R::Act { to_front: false }, "{command:?}, closed");
        assert_eq!(settings_route(System::Linux, command, true, keys), R::Act { to_front: false }, "{command:?}, Linux");
    }
    assert_eq!(route(keys, Command::Stop), R::Act { to_front: true }, "Escape's Stop is no close");
    assert_eq!(settings_route(System::Linux, Command::CloseRow, true, keys), R::Act { to_front: false }, "Linux: as ever");
    assert_eq!(settings_window_close(keys), R::CloseSettings, "chooser down: the window closes");

    keys.apply(KeyEvent::Chooser(true));
    keys.apply(KeyEvent::Settings(false));
    assert!(keys.settings_key(), "its sheet counts as Settings'");
    assert_eq!(route(keys, Command::CloseRow), R::Ignore, "no Settings hidden under its sheet");
    assert_eq!(settings_route(System::Linux, Command::CloseRow, true, keys), R::Act { to_front: false }, "Linux: the browser's Close row still closes a lane");
    assert_eq!(settings_window_close(keys), R::Ignore, "a Settings close is ignored via close_settings");
    assert_eq!(route(keys, Command::NewRow), R::Act { to_front: true });
    keys.apply(KeyEvent::Chooser(false));
    keys.apply(KeyEvent::Settings(true));
    assert_eq!(route(keys, Command::CloseRow), R::CloseSettings, "the sheet answered: Settings key again");

    for elsewhere in ["the print sheet", "the About panel", "another app"] {
        let mut k = keys;
        k.apply(KeyEvent::Settings(false));
        assert!(!k.settings_key(), "{elsewhere}");
        assert_eq!(route(k, Command::CloseRow), R::Act { to_front: false }, "{elsewhere}: Settings untouched");
    }

    let ui = Ui::new(Navigator::new(), String::new());
    let greyed = ui.menu_items(System::Mac);
    let close = |items: &[MenuItemState]| items.iter().find(|i| i.command == Command::CloseRow).map(|i| i.enabled);
    assert_eq!(close(&greyed), Some(false), "control: nothing shown, Close row is greyed");
    let keyed = with_settings_key(greyed.clone(), true);
    assert_eq!(close(&keyed), Some(true), "Settings key: Close row enabled, so ⌘W reaches it");
    assert!(keyed.iter().zip(&greyed).all(|(a, b)| a.command == Command::CloseRow || a == b), "nothing else changes");
    assert_eq!(with_settings_key(greyed.clone(), false), greyed, "elsewhere: as ever");
}
```

The keys that close the window are each system's (Familiarity): the
system's close-window key, Close row's (⌘W on the Mac, Ctrl+W on Linux),
on both, and Escape on Linux only (GNOME's preferences windows close on
it; Safari's Settings doesn't). The page passes Escape and W on with
their modifiers, and the key is read as a chord; ⌘W on the Mac comes as
the menu bar's Close row, judged by its chord the same way. Nothing else
closes it: W alone (typed in the Home field), Escape with a modifier,
the other system's close key. This fails if either system's window
closes on a key its own windows don't close on, or doesn't on one they
do.

```rust
#[test]
fn the_settings_window_closes_on_each_systems_keys() {
    use SettingsKey as K;
    let key = |k: K, ctrl, shift, alt, meta| k.chord(ctrl, shift, alt, meta);
    let escape = key(K::Escape, false, false, false, false);
    let (ctrl_w, cmd_w) = (key(K::W, true, false, false, false), key(K::W, false, false, false, true));
    assert!(closes_settings(System::Linux, escape) && closes_settings(System::Linux, ctrl_w));
    assert!(!closes_settings(System::Linux, cmd_w), "Super+W isn't Linux's close key");
    assert!(closes_settings(System::Mac, cmd_w), "⌘W, as Safari's Settings");
    assert!(!closes_settings(System::Mac, escape), "Safari's Settings stays open on Escape");
    assert!(!closes_settings(System::Mac, ctrl_w));
    for system in [System::Linux, System::Mac] {
        assert_eq!(Some(if system == System::Mac { cmd_w } else { ctrl_w }), chord(system, Command::CloseRow), "Close row's key ({system:?})");
        for other in [
            key(K::W, false, false, false, false),
            key(K::W, true, true, false, false),
            key(K::W, false, true, false, true),
            key(K::Escape, false, true, false, false),
            key(K::Escape, true, false, false, false),
            key(K::Escape, false, false, true, false),
        ] {
            assert!(!closes_settings(system, other), "{other:?} on {system:?}");
        }
    }
}
```

The bar fits at the minimum width (D198): by the bar's CSS
(`assets/chrome/index.html`: 34 px buttons, 4 px gaps, 8 px of padding
each side, the field's own 4 px margins), the address field keeps at
least 190 px between its buttons on both systems, nine buttons each:
before it the Sidebar's, Back, Forward, Reload, Home and New, after it
the shield, ☰ on Linux or the gear on the Mac (D180; on the Mac it is
Settings: the Human, 2026-11-24), and last the bell, the one button of
Notices and Downloads (the Human, 2026-12-05). Computed from the CSS's
numbers, not measured (the `settings` integration scenario measures the
bar at 600 px). This fails if the minimum width is lowered, or a button
joins the bar, without room for the field.

```rust
#[test]
fn the_bar_fits_at_the_minimum_width() {
    let field = |buttons: u32| MIN_WIDTH - 2 * BAR_INSET - buttons * BUTTON_STEP - 8;
    assert_eq!(field(9), 234, "rows, back, forward, reload, home, new, shield, ☰, bell");
    assert_eq!(FIELD_X + FIELD_RIGHT + field(9), MIN_WIDTH, "the suggestion list's insets are the field's");
    assert!(field(9) >= 190);
}
```

The bar's last button works as each system expects (`MenuButton`; the
Human, 2026-11-24): ☰ on Linux, the gear on the Mac (each system's bar
page is served with its own icon, `wrapper::bar_page`). On Linux it is the menu's:
named Menu, it takes `toggle-menu` and not `open-settings`, so the
Settings window opens only from its menu's Settings… (or Ctrl+,). On the
Mac it is Settings: named so, its tooltip giving the Mac's key for
Settings… as the Mac writes it, it takes `open-settings` and not
`toggle-menu`, so no ☰ menu opens there. Every other bar message is taken
on both. The bar's
state carries it, whatever the bar shows, and serializes as the page
reads it (`menuButton`, with `opens`, `label` and `title`). This fails if
either system's ☰ opens the other's, or the Mac's name or tooltip isn't
Settings'.

```rust
#[test]
fn the_menu_button_works_as_each_system_expects() {
    assert_eq!(menu_button(System::Linux), MenuButton::Menu);
    assert_eq!(menu_button(System::Mac), MenuButton::Settings);
    let linux = menu_button_state(System::Linux);
    assert_eq!((linux.opens, linux.label, linux.title.as_str()), (MenuButton::Menu, "Menu", "Menu"));
    let mac = menu_button_state(System::Mac);
    assert_eq!((mac.opens, mac.label, mac.title.as_str()), (MenuButton::Settings, "Settings", "Settings (⌘,)"));
    let key = key_label(System::Mac, chord(System::Mac, Command::Settings).expect("Settings… has a key"));
    assert_eq!(mac.title, format!("Settings ({key})"), "the key table's, not a copy of it");

    let (menu, settings) = (ChromeMessage::ToggleMenu {}, ChromeMessage::OpenSettings {});
    assert!(MenuButton::Menu.takes(&menu) && !MenuButton::Menu.takes(&settings), "Linux: the menu, no Settings from ☰ itself");
    assert!(MenuButton::Settings.takes(&settings) && !MenuButton::Settings.takes(&menu), "the Mac: the Settings window, no ☰ menu");
    for other in [ChromeMessage::ClosePopup {}, ChromeMessage::ToggleRightPane {}, ChromeMessage::Back {}] {
        assert!(MenuButton::Menu.takes(&other) && MenuButton::Settings.takes(&other), "{other:?} is taken on both");
    }

    let mut ui = sample_ui();
    let state = ui.bar(BarPage::default(), false, false).expect("a first state");
    assert_eq!(state.menu_button, menu_button_state(SYSTEM));
    let json = serde_json::to_value(&state).expect("it serializes");
    assert_eq!(json["menuButton"]["opens"], if SYSTEM == System::Mac { "settings" } else { "menu" });
    assert!(json["menuButton"]["label"].is_string() && json["menuButton"]["title"].is_string());
}
```

### The Settings window's messages

The Settings window's messages are its own, of a closed set: it is
ready, a key that may close it (Escape or W, with all four modifiers
given), a Home address typed (any text: Rust checks it), a default zoom
(one of the steps only), an appearance (one of the three only), Option
as Meta on or off, a Shell typed (any text), a terminal font family
(any text) and a font size (a whole number from 9 to 32 only), Choose… for the
downloads folder, Check for updates now, and a member of the trust
switch with its setting, each only one this browser has. This fails if
another view's message, an unknown field or key, a zoom that isn't a
step, an appearance that isn't one, a font size that isn't one, a Shell
with arguments of its own, or a member or setting that isn't one is
taken.

```rust
#[test]
fn the_settings_windows_messages_are_its_own() {
    use SettingsMessage as M;
    assert_eq!(parse_settings(r#"{"type":"ready"}"#), Some(M::Ready {}));
    assert_eq!(
        parse_settings(r#"{"type":"key","key":"escape","ctrl":false,"shift":false,"alt":false,"meta":false}"#),
        Some(M::Key { key: SettingsKey::Escape, ctrl: false, shift: false, alt: false, meta: false })
    );
    assert_eq!(
        parse_settings(r#"{"type":"key","key":"w","ctrl":true,"shift":false,"alt":false,"meta":false}"#),
        Some(M::Key { key: SettingsKey::W, ctrl: true, shift: false, alt: false, meta: false })
    );
    assert_eq!(parse_settings(r#"{"type":"home","address":"hello"}"#), Some(M::Home { address: "hello".into() }));
    assert_eq!(parse_settings(r#"{"type":"home","address":""}"#), Some(M::Home { address: String::new() }));
    assert_eq!(parse_settings(r#"{"type":"zoom","level":1.25}"#), Some(M::Zoom { level: 1.25 }));
    assert_eq!(parse_settings(r#"{"type":"option-as-meta","on":true}"#), Some(M::OptionAsMeta { on: true }));
    assert_eq!(parse_settings(r#"{"type":"develop","on":true}"#), Some(M::Develop { on: true }));
    assert_eq!(parse_settings(r#"{"type":"develop","on":false}"#), Some(M::Develop { on: false }));
    assert_eq!(parse_settings(r#"{"type":"shell","path":"/bin/zsh"}"#), Some(M::Shell { path: "/bin/zsh".into() }));
    assert_eq!(parse_settings(r#"{"type":"shell","path":""}"#), Some(M::Shell { path: String::new() }));
    assert_eq!(parse_settings(r#"{"type":"terminal-font","family":"Liberation Mono"}"#), Some(M::TerminalFont { family: "Liberation Mono".into() }));
    assert_eq!(parse_settings(r#"{"type":"terminal-font","family":""}"#), Some(M::TerminalFont { family: String::new() }));
    for size in [9, 13, 32] {
        let raw = format!(r#"{{"type":"terminal-font-size","size":{size}}}"#);
        assert_eq!(parse_settings(&raw), Some(M::TerminalFontSize { size }), "{raw}");
    }
    for (appearance, word) in [(Appearance::System, "system"), (Appearance::Light, "light"), (Appearance::Dark, "dark")] {
        let raw = format!(r#"{{"type":"appearance","appearance":"{word}"}}"#);
        assert_eq!(parse_settings(&raw), Some(M::Appearance { appearance }), "{raw}");
    }
    assert_eq!(parse_settings(r#"{"type":"choose-downloads"}"#), Some(M::ChooseDownloads {}));
    assert_eq!(parse_settings(r#"{"type":"check-lists"}"#), Some(M::CheckLists {}));
    assert_eq!(
        parse_settings(r#"{"type":"trust-at-launch","value":"always-untrusted"}"#),
        Some(M::TrustAtLaunch { value: TrustAtLaunch::AlwaysUntrusted })
    );
    assert_eq!(parse_settings(r#"{"type":"trust-at-launch","value":"as-quit"}"#), Some(M::TrustAtLaunch { value: TrustAtLaunch::AsQuit }));
    for (member, key) in [(Member::Blocking, "blocking"), (Member::SiteData, "site-data"), (Member::History, "history")] {
        for (link, word) in [(Link::Follows, "follow-trust"), (Link::Safer, "always-safer"), (Link::Looser, "always-looser")] {
            let raw = format!(r#"{{"type":"trust","member":"{key}","link":"{word}"}}"#);
            assert_eq!(parse_settings(&raw), Some(M::Trust { member, link }), "{raw}");
        }
    }
    for bad in [
        r#"{"type":"trust","member":"passwords","link":"always-looser"}"#,
        r#"{"type":"trust","member":"history","link":"looser"}"#,
        r#"{"type":"trust","member":"history","link":"always-looser","trusted":true}"#,
        r#"{"type":"trust","member":"site_data","link":"always-looser"}"#,
        r#"{"type":"trust","link":"always-looser"}"#,
        r#"{"type":"trust","member":"history"}"#,
        r#"{"type":"trust","member":["history"],"link":"always-looser"}"#,
        r#"{"type":"zoom","level":1.3}"#,
        r#"{"type":"zoom","level":"1.25"}"#,
        r#"{"type":"appearance","appearance":"auto"}"#,
        r#"{"type":"appearance","appearance":"Dark"}"#,
        r#"{"type":"appearance"}"#,
        r#"{"type":"appearance","appearance":"dark","system":true}"#,
        r#"{"type":"home"}"#,
        r#"{"type":"choose-downloads","path":"/etc"}"#,
        r#"{"type":"navigate","input":"x"}"#,
        r#"{"type":"trust-at-launch","value":"always"}"#,
        r#"{"type":"trust-at-launch","value":true}"#,
        r#"{"type":"trust-at-launch"}"#,
        r#"{"type":"option-as-meta","on":1}"#,
        r#"{"type":"develop","on":"true"}"#,
        r#"{"type":"develop"}"#,
        r#"{"type":"develop","on":true,"menu":true}"#,
        r#"{"type":"shell"}"#,
        r#"{"type":"shell","path":["/bin/sh"]}"#,
        r#"{"type":"shell","path":"/bin/sh","args":"-l"}"#,
        r#"{"type":"terminal-font","family":7}"#,
        r#"{"type":"terminal-font-size","size":8}"#,
        r#"{"type":"terminal-font-size","size":33}"#,
        r#"{"type":"terminal-font-size","size":13.5}"#,
        r#"{"type":"terminal-font-size","size":"13"}"#,
        r#"{"type":"terminal-font-size","size":-13}"#,
        r#"{"type":"close"}"#,
        r#"{"type":"key","key":"q","ctrl":true,"shift":false,"alt":false,"meta":false}"#,
        r#"{"type":"key","key":"escape"}"#,
        r#"{"type":"key","key":"escape","ctrl":false,"shift":false,"alt":false,"meta":false,"x":1}"#,
        "{",
    ] {
        assert_eq!(parse_settings(bad), None, "{bad}");
    }
    let huge = format!(r#"{{"type":"home","address":"{}"}}"#, "a".repeat(MAX_MESSAGE_BYTES));
    assert_eq!(parse_settings(&huge), None, "over the size limit");
}
```

The page's Trust group has a list for each member, `trust-<key>`,
naming its member as the message does, with the three settings as the
message writes them, following the switch first, so the page can only
send what `parse_settings` takes. The state it is sent names each member
and its setting the same way. This fails if a member has no list on the
page, a list offers a setting Rust doesn't read, or the state's words
aren't the page's.

```rust
#[test]
fn the_pages_trust_lists_are_the_members() {
    let page = include_str!("../assets/chrome/settings.html");
    for member in MEMBERS {
        let key = member.key();
        let at = page.find(&format!(r#"<select id="trust-{key}" data-member="{key}""#)).unwrap_or_else(|| panic!("{key}'s list"));
        let list = &page[at..at + page[at..].find("</select>").unwrap()];
        let values: Vec<&str> = list.split(r#"<option value=""#).skip(1).map(|o| &o[..o.find('"').unwrap()]).collect();
        assert_eq!(values, ["follow-trust", "always-safer", "always-looser"], "{key}");
        for v in values {
            let raw = format!(r#"{{"type":"trust","member":"{key}","link":"{v}"}}"#);
            assert!(parse_settings(&raw).is_some(), "{raw}");
        }
    }
    assert_eq!(page.matches("data-member=").count(), MEMBERS.len(), "no list for a member this browser hasn't");
    let launch = page.find(r#"<select id="trust-at-launch""#).expect("At launch");
    let list = &page[launch..launch + page[launch..].find("</select>").unwrap()];
    assert!(list.contains("as-quit") && list.contains("As it was at quit"));
    assert!(list.contains("always-untrusted") && list.contains("Always untrusted"));
    assert!(!list.contains("data-member"), "At launch is not a member");
    let state = serde_json::to_value(MEMBERS.map(|m| (m, Link::Safer))).unwrap();
    assert_eq!(state, serde_json::json!([["blocking", "always-safer"], ["site-data", "always-safer"], ["history", "always-safer"], ["address-passwords", "always-safer"]]));
}
```

The page's tabs (the Human, 2026-12-05) are a tablist of two, General
then Trust, each a tab naming its panel (`aria-controls`) and named by
it (`aria-labelledby`), General shown first and the only one in the Tab
order; General's panel holds the General, Develop and Terminal groups,
Terminal last, below Develop's toggle (D289), and hidden until the page
is told the Develop menu is on, Trust's
the Trust and Block lists groups, and every control is in one of the
two. This fails if a group is in the wrong tab, a control is outside
both panels, Terminal shows before the state says so, or the tabs and
panels don't name each other.

```rust
#[test]
fn the_settings_pages_tabs_hold_their_groups() {
    let page = include_str!("../assets/chrome/settings.html");
    let body = &page[page.find("<body>").unwrap()..];
    let tabs = &body[body.find(r#"role="tablist""#).unwrap()..body.find("<main>").unwrap()];
    assert_eq!(
        tabs.matches(r#"role="tab""#).count(),
        2,
        "General and Trust, no more: Develop is a group of General's (D289)"
    );
    for (tab, selected, index) in [("general", "true", "0"), ("trust", "false", "-1")] {
        let want = format!(
            r#"id="tab-{tab}" type="button" role="tab" aria-selected="{selected}" aria-controls="panel-{tab}" tabindex="{index}""#
        );
        assert!(tabs.contains(&want), "{want}");
        assert!(body.contains(&format!(r#"<div id="panel-{tab}" role="tabpanel" aria-labelledby="tab-{tab}""#)), "{tab}'s panel");
    }
    assert!(tabs.find(">General<").unwrap() < tabs.find(">Trust<").unwrap(), "General first");
    let general = body.find(r#"id="panel-general""#).unwrap();
    let trust = body.find(r#"id="panel-trust""#).unwrap();
    let end = body.find("</main>").unwrap();
    assert!(body[trust..].starts_with(r#"id="panel-trust" role="tabpanel" aria-labelledby="tab-trust" hidden>"#), "Trust's hidden at first");
    let at = |id: &str| body.find(&format!(r#"id="{id}""#)).unwrap_or_else(|| panic!("{id}"));
    for id in ["general-head", "home", "choose-downloads", "zoom", "appearance", "terminal-head", "shell", "terminal-font", "terminal-font-size", "option-as-meta", "develop-head", "develop"] {
        assert!((general..trust).contains(&at(id)), "{id} is in General's panel");
    }
    assert!(at("appearance") < at("develop-head") && at("develop") < at("terminal-head"), "General, Develop, then Terminal below its toggle");
    assert!(
        body.contains(r#"<div class="group" id="terminal-group" role="group" aria-labelledby="terminal-head" hidden>"#),
        "Terminal's group hidden until the state says the Develop menu is on"
    );
    assert!(body[at("develop")..].starts_with(r#"id="develop" type="checkbox""#), "one toggle, not the Trusted and Secure pair (D291)");
    for id in ["trust-head", "trust-note", "trust-blocking", "trust-at-launch", "lists-head", "check-lists", "lists-updated"] {
        assert!((trust..end).contains(&at(id)), "{id} is in Trust's panel");
    }
    let tablist = body.find(r#"role="tablist""#).unwrap()..body.find("<main>").unwrap();
    for control in ["<input", "<select", "<button"] {
        for (i, _) in body.match_indices(control) {
            let a_tab = control == "<button" && tablist.contains(&i);
            assert!(a_tab || (general..end).contains(&i), "a {control} outside the tabs and panels");
        }
    }
}
```

## The favorites (M6 T16)

These check the favorites (`ui.md`, "The favorites"): which addresses can
be starred and how one is matched, the list's add, remove and toggle,
the file's text, its reading and saving, a damaged file set aside, the
star's state in the bar, the star's toggle on the shown page, the menu
item, and the launcher's messages. `favorites_folder` is a folder of its
own for one test's file, as `settings_folder` is.

```rust
fn one_page(f: &Favorites) -> Vec<Favorite> {
    f.entries().into_iter().filter(|e| e.len() == 1).map(|e| e[0].clone()).collect()
}

fn favorites_folder(tag: &str) -> std::path::PathBuf {
    let dir = std::env::temp_dir().join(format!("mako-favorites-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}
```

### Which addresses can be starred

A web page's `http:` or `https:` address and a local file's `file:` one
can be starred, in the URL parser's standard form with the fragment
taken off, the query kept; `data:`, `blob:`, `about:blank`,
`javascript:`, text that isn't an address, and one longer than
`MAX_URL` can't. This fails if a page and a place in it are two
favorites, if two queries are one, or if an address that can't be opened
again as the user's can be starred.

```rust
#[test]
fn only_web_pages_and_local_files_can_be_starred_without_their_fragment() {
    assert_eq!(favorite_address("https://example.com/a#part").as_deref(), Some("https://example.com/a"));
    assert_eq!(favorite_address("https://EXAMPLE.com").as_deref(), Some("https://example.com/"), "the standard form");
    assert_eq!(favorite_address("http://localhost:8080/x?q=1#f").as_deref(), Some("http://localhost:8080/x?q=1"));
    assert_eq!(favorite_address("file:///tmp/a.html#top").as_deref(), Some("file:///tmp/a.html"));
    assert_ne!(favorite_address("https://example.com/?q=1"), favorite_address("https://example.com/?q=2"));
    let long = format!("https://example.com/{}", "a".repeat(MAX_URL));
    for refused in ["data:text/html,hi", "blob:https://example.com/1", "about:blank", "about:", "javascript:alert(1)", "", "hello", &long] {
        assert_eq!(favorite_address(refused), None, "{refused:.60}");
    }
}
```

### The list

`add` stars an address at the end, once, with the page's title as
the rows bound one; `contains` and `remove` find it by its starred form,
so the same page with a fragment is it; `toggle` stars what isn't and
unstars what is, and leaves the list as it is for an address that can't
be starred. The title kept is the one given when starred. This fails if
an address can be in the list twice, if the fragment matters, or if a
refused address changes the list.

```rust
#[test]
fn favorites_are_added_removed_and_toggled_by_their_address() {
    let mut f = Favorites::default();
    assert!(f.add("https://a.example/page#top", "  A page  "));
    assert!(!f.add("https://a.example/page", "Again"), "once only");
    assert!(f.add("file:///tmp/b.html", ""));
    assert_eq!(
        one_page(&f),
        [
            Favorite { url: "https://a.example/page".into(), title: "A page".into() },
            Favorite { url: "file:///tmp/b.html".into(), title: String::new() },
        ],
        "in the order starred, the title bounded as the rows bound one"
    );
    assert!(f.contains("https://a.example/page#elsewhere"));
    assert!(!f.contains("https://a.example/other"));
    assert!(!f.contains("data:text/html,x"));
    assert!(f.remove("https://a.example/page#x"));
    assert!(!f.remove("https://a.example/page"), "gone already");
    assert_eq!(f.toggle("https://c.example/", "C"), Some(true));
    assert_eq!(f.toggle("https://c.example/#again", "C"), Some(false));
    assert_eq!(f.toggle("about:blank", "Blank"), None);
    assert!(!f.add("data:text/html,x", "x"));
    assert_eq!(one_page(&f).len(), 1, "only the local file is left");
    let long = "x".repeat(MAX_TITLE_CHARS + 50);
    assert!(f.add("https://d.example/", &long));
    assert_eq!(one_page(&f)[1].title.chars().count(), MAX_TITLE_CHARS);
}
```

### The file's text

The list is written as its version, 3, and one `[[item]]` table each,
in order, a one-page favorite as its `url` and `title`, a lane as its
`[[item.page]]` tables (M6 T36), and read back as it was; an empty list
is the version alone. This fails if the round trip loses a favorite, a
page of a lane, a title or a place.

```rust
#[test]
fn the_favorites_file_round_trips() {
    let mut f = Favorites::default();
    assert_eq!(Favorites::from_toml(&f.to_toml()), Ok(Favorites::default()));
    assert_eq!(f.to_toml().trim(), "version = 3");
    f.add("https://b.example/", "B \"quoted\"");
    let lane = [("https://l1.example/".to_string(), "L1".to_string()), ("file:///tmp/l2.html".to_string(), String::new())];
    assert_eq!(f.toggle_lane(&lane), Some(true));
    f.add("https://a.example/", "A");
    let text = f.to_toml();
    assert!(text.starts_with("version = 3\n"), "{text}");
    assert_eq!(text.matches("[[item]]").count(), 3, "{text}");
    assert_eq!(text.matches("[[item.page]]").count(), 2, "{text}");
    assert!(text.find("b.example").unwrap() < text.find("l1.example").unwrap(), "in the list's order");
    assert!(text.find("l2.html").unwrap() < text.find("a.example").unwrap(), "in the list's order");
    assert_eq!(Favorites::from_toml(&text), Ok(f));
}
```

A version-1 file (M6 T16's, one-page favorites only) is read as it was
written, each a loose one-page favorite in its order; the next save
writes version 3, which reads back the same. This fails if an old file
is refused, or loses a favorite.

```rust
#[test]
fn a_version_1_favorites_file_is_read() {
    let v1 = "version = 1\n\n[[favorite]]\nurl = \"https://a.example/\"\ntitle = \"A\"\n\n[[favorite]]\nurl = \"file:///tmp/b.html\"\ntitle = \"\"\n";
    let f = Favorites::from_toml(v1).expect("an old file reads");
    assert_eq!(
        one_page(&f),
        [
            Favorite { url: "https://a.example/".into(), title: "A".into() },
            Favorite { url: "file:///tmp/b.html".into(), title: String::new() },
        ]
    );
    assert_eq!(f.entries().len(), 2);
    let v3 = f.to_toml();
    assert!(v3.starts_with("version = 3\n") && !v3.contains("[[item.page]]") && v3.contains("kind = \"favorite\""), "{v3}");
    assert_eq!(Favorites::from_toml(&v3), Ok(f));
    assert!(Favorites::from_toml("version = 1\n[[favorite]]\n[[favorite.page]]\nurl = \"https://a.example/\"\ntitle = \"\"\n").is_err(),
        "version 1 has no lanes");
}
```

A file is damaged, whole, when it isn't TOML, has no version or another
version, a key the format doesn't have (at the top or in a favorite), a
favorite missing its title, an address that can't be starred or isn't in
its starred form, or one address twice. This fails if a file edited by
hand to hold a `javascript:` address, or anything else the list can't
hold, is read. A lane (version 2) is damaged with one page or four, with
a `url` or `title` of its own beside its pages, with a page that can't
be starred, or twice; a page and a lane of it, or two lanes of the same
pages in two orders, are not twice.

```rust
#[test]
fn a_favorites_file_the_list_cant_hold_is_damaged() {
    let fav = |url: &str| format!("version = 1\n[[favorite]]\nurl = \"{url}\"\ntitle = \"t\"\n");
    let lane = |urls: &[&str]| {
        urls.iter().fold("\n[[favorite]]\n".to_string(), |s, u| format!("{s}[[favorite.page]]\nurl = \"{u}\"\ntitle = \"t\"\n"))
    };
    let (a, b) = ("https://a.example/", "https://b.example/");
    assert!(Favorites::from_toml(&fav(a)).is_ok(), "control");
    let both = format!("version = 2\n{}{}{}", fav(a).replace("version = 1\n", ""), lane(&[a, b]), lane(&[b, a]));
    assert_eq!(Favorites::from_toml(&both).map(|f| f.entries().len()), Ok(3), "control: a page and its lanes are three");
    for bad in [
        "not toml [".to_string(),
        "[[favorite]]\nurl = \"https://a.example/\"\ntitle = \"\"\n".to_string(),
        "version = 4\n".to_string(),
        format!("version = 2\n{}", lane(&[a])),
        format!("version = 2\n{}", lane(&[a, b, a, b])),
        format!("version = 2\n{}", lane(&[a, "javascript:alert(1)"])),
        format!("version = 2\n{}", lane(&[a, "https://b.example/#f"])),
        format!("version = 2\n{}{}", lane(&[a, b]), lane(&[a, b])),
        format!("version = 2\n{}", lane(&[a, b]).replace("[[favorite]]\n", "[[favorite]]\nurl = \"https://a.example/\"\n")),
        format!("version = 2\n{}", lane(&[a, b]).replace("[[favorite]]\n", "[[favorite]]\ntitle = \"x\"\n")),
        format!("version = 2\n{}", lane(&[a, b]).replacen("title = \"t\"\n", "title = \"t\"\nzoom = 1.0\n", 1)),
        "version = 2\n[[favorite]]\nurl = \"https://a.example/\"\n".to_string(),
        "version = 1\nextra = 1\n".to_string(),
        "version = 1\n[[favorite]]\nurl = \"https://a.example/\"\ntitle = \"\"\norder = 1\n".to_string(),
        "version = 1\n[[favorite]]\nurl = \"https://a.example/\"\n".to_string(),
        fav("javascript:alert(1)"),
        fav("data:text/html,x"),
        fav("https://a.example/#frag"),
        fav("https://A.example"),
        format!("{}[[favorite]]\nurl = \"https://a.example/\"\ntitle = \"again\"\n", fav("https://a.example/")),
    ] {
        assert!(Favorites::from_toml(&bad).is_err(), "{bad}");
    }
}
```

### Reading and saving the file

No file is no favorites, and reading writes nothing; a change is
written, atomically, with no temporary file left, and read back the same
at the next launch; an unchanged list isn't written again. This fails if
a missing file is taken as damaged, or the list isn't kept.

```rust
#[test]
fn the_favorites_file_is_written_on_a_change_and_read_back() {
    let dir = favorites_folder("saved");
    let (mut file, mut f, aside) = FavoritesFile::read(&dir);
    assert!(aside.is_none() && one_page(&f).is_empty());
    assert!(!dir.join("favorites.toml").exists(), "reading writes nothing");
    assert!(matches!(file.save(&f), Saved::Written), "the first save writes the empty list");
    assert!(matches!(file.save(&f), Saved::Unchanged));
    f.add("https://a.example/", "A");
    assert!(matches!(file.save(&f), Saved::Written));
    assert!(matches!(file.save(&f), Saved::Unchanged));
    let (_, again, aside) = FavoritesFile::read(&dir);
    assert!(aside.is_none());
    assert_eq!(again, f);
    let left: Vec<_> = std::fs::read_dir(&dir).unwrap().flatten().map(|e| e.file_name()).collect();
    assert_eq!(left, ["favorites.toml"], "no temporary file is left");
    let _ = std::fs::remove_dir_all(&dir);
}
```

A damaged file is set aside as the navigator's is (D31): renamed
`favorites.toml.damaged-<stamp>`, kept whole, the list empty, and a
notice for the pane naming why and where it was kept; a save then writes
a new file beside it. One that can't be read at all (a folder in its
place) is set aside too. This fails if a damaged file is lost or written
over.

```rust
#[test]
fn a_damaged_favorites_file_is_kept_aside() {
    let dir = favorites_folder("damaged");
    let damaged = "version = 1\n[[favorite]]\nurl = \"javascript:alert(1)\"\ntitle = \"x\"\n";
    std::fs::write(dir.join("favorites.toml"), damaged).unwrap();
    let (mut file, mut f, aside) = FavoritesFile::read(&dir);
    let aside = aside.expect("set aside");
    assert!(aside.saving && one_page(&f).is_empty());
    assert!(aside.notice.contains("favorites couldn't be read") && aside.notice.contains("favorites.toml.damaged-"), "{}", aside.notice);
    assert_eq!(std::fs::read_to_string(&aside.kept).unwrap(), damaged, "kept whole");
    assert!(!dir.join("favorites.toml").exists());
    f.add("https://a.example/", "A");
    assert!(matches!(file.save(&f), Saved::Written));
    assert_eq!(std::fs::read_to_string(&aside.kept).unwrap(), damaged, "never written over");
    let _ = std::fs::remove_dir_all(&dir);

    let dir = favorites_folder("folder");
    std::fs::create_dir(dir.join("favorites.toml")).unwrap();
    let (_, f, aside) = FavoritesFile::read(&dir);
    let aside = aside.expect("a folder in its place is set aside too");
    assert!(aside.kept.is_dir() && one_page(&f).is_empty());
    let _ = std::fs::remove_dir_all(&dir);
}
```

### Sections in the list

A version-3 file keeps sections and loose favorites in order, collapsed
state included, and a version-2 file is read as loose favorites and
written back as version 3. Deleting a section, collapsed or empty,
leaves its favorites where it was. A favorite moves into a section, out
of it, and from one section to another; a lane does too. An unknown
section id is refused. Starring a page that is already inside a section
takes it out of the section. While a filter is set, only a section that
holds a match is sent, and it is sent open. This fails if a section
swallows a favorite on delete, a move lands in the wrong list, a
collapsed section comes back open, or an id the list doesn't hold
changes it.

```rust
#[test]
fn favorites_sections_round_trip_move_and_refuse_an_unknown_id() {
    let page = |url: &str, title: &str| Favorite { url: url.into(), title: title.into() };
    let urls = |list: &[&str]| -> Vec<String> { list.iter().map(|u| (*u).to_string()).collect() };
    let (a, b, c) = ("https://a.example/", "https://b.example/", "https://c.example/");
    let v2 = "version = 2\n\n[[favorite]]\nurl = \"https://a.example/\"\ntitle = \"A\"\n\n[[favorite]]\n\n[[favorite.page]]\nurl = \"https://b.example/\"\ntitle = \"B\"\n\n[[favorite.page]]\nurl = \"https://c.example/\"\ntitle = \"C\"\n";
    let mut f = Favorites::from_toml(v2).expect("version 2 reads as loose favorites");
    assert!(f.section("e1").is_none());
    assert_eq!(f.entries().len(), 2);
    let saved = f.to_toml();
    assert!(saved.starts_with("version = 3\n") && saved.contains("kind = \"favorite\""), "{saved}");
    assert_eq!(Favorites::from_toml(&saved).unwrap().entries().len(), 2, "saved as version 3");

    let work = f.new_section(0, "  Work  ");
    assert_eq!(f.section(&work).map(|s| s.name.as_str()), Some("Work"));
    assert!(f.move_entry(&urls(&[a]), Some(&work), 0), "into the section");
    let lane = urls(&[b, c]);
    assert!(f.move_entry(&lane, Some(&work), 5), "a lane, past the end of the section");
    assert_eq!(f.section(&work).map(|s| s.entries.len()), Some(2));
    assert!(!f.entries().is_empty());
    assert_eq!(one_page(&f), [page(a, "A")], "the page stays a one-page favorite, in order, inside the section");
    assert!(f.contains_lane(&lane));
    let other = f.new_section(9, "Other");
    assert!(f.move_entry(&lane, Some(&other), 0), "between sections");
    assert_eq!(f.section(&work).map(|s| s.entries.len()), Some(1));
    assert!(f.move_entry(&lane, None, 0), "out of the section, to the top of the list");
    assert!(f.section(&other).unwrap().entries.is_empty(), "the section it left is empty");
    assert_eq!(f.entries()[0].len(), 2, "the lane is loose, first");
    assert!(f.set_collapsed(&work, true));
    assert!(!f.set_collapsed(&work, true), "already collapsed");
    assert!(f.section(&work).unwrap().collapsed);
    let text = f.to_toml();
    let back = Favorites::from_toml(&text).unwrap();
    assert_eq!(back.section(&work).map(|s| (s.collapsed, s.entries.len())), Some((true, 1)));
    assert!(text.contains("collapsed = true"), "{text}");

    assert!(f.delete_section(&work), "deleting a collapsed section");
    assert!(f.section(&work).is_none());
    assert!(f.contains(a), "its favorite stays, in its place");
    let empty = f.new_section(0, "Empty");
    assert!(f.delete_section(&empty));
    assert!(!f.delete_section(&empty));
    assert!(!f.rename_section("e9", "Nope"), "an id this list doesn't hold");
    assert!(!f.set_collapsed("e9", true));
    assert!(!f.move_section("e9", 0));
    assert!(!f.move_entry(&urls(&[a]), Some("e9"), 0), "an unknown section refuses the move");
    assert!(f.contains(a));

    let again = f.new_section(0, "Again");
    assert!(f.move_entry(&urls(&[a]), Some(&again), 0));
    assert_eq!(f.toggle(a, "A"), Some(false), "unstarring removes it from its section");
    assert!(f.section(&again).unwrap().entries.is_empty());
    assert!(!f.contains(a));

    let mut ui = sample_ui();
    ui.favorites = f;
    assert!(ui.rows.set_tab(Tab::Favorites));
    let shown = ui.favorites_pane();
    assert!(shown.sections.iter().any(|s| s.id == other && shown.items.iter().all(|i| i.section != other)));
    let header = shown.sections.iter().find(|s| s.id == again).unwrap();
    assert_eq!(header.at, 0);
    assert!(ui.favorites.set_collapsed(&again, true));
    ui.favorites.add("https://z.example/", "Zed");
    assert!(ui.favorites.move_entry(&urls(&["https://z.example/"]), Some(&again), 0));
    assert!(ui.set_filter(Tab::Favorites, "zed"));
    let filtered = ui.favorites_pane();
    assert_eq!(filtered.sections.len(), 1);
    assert!(!filtered.sections[0].collapsed, "a match is shown open");
    assert_eq!(filtered.items[0].section, again);
    assert!(ui.favorites.section(&again).unwrap().collapsed, "the saved state stays collapsed");
    assert!(!ui.favorites_section(&PaneMessage::DeleteSection { list: SectionList::Favorites, section: "e9".into() }));
    assert!(!ui.favorites_section(&PaneMessage::MoveSection { list: SectionList::Favorites, section: again.clone(), at: 1 }), "filtered: a section isn't dragged");
    assert!(ui.set_filter(Tab::Favorites, ""));
    assert!(ui.favorites_section(&PaneMessage::RenameSection { list: SectionList::Favorites, section: again.clone(), name: "Named".into() }));
    assert_eq!(ui.favorites.section(&again).map(|s| s.name.as_str()), Some("Named"));
}
```

A version-3 file renews a section id that repeats one before it, or is
empty, as a version-5 navigator file does: the first holder keeps a
repeated id, and the new id is one no section holds and the counter can
continue from. An id `valid_id` refuses is damaged. The counter starts
above every id kept, and a file whose highest id leaves no room for
another (`LAST_ID`) is damaged; one id below that still loads, and the
next section takes the last id. This fails if a repeated or empty id is
left as it was, a bad id is read, or a new section reuses an id the file
held.

```rust
#[test]
fn a_version_3_file_renews_section_ids_and_counts_past_them() {
    let section = |id: &str, name: &str| format!("[[item]]\nkind = \"section\"\nid = \"{id}\"\nname = \"{name}\"\n");
    let ids_of = |f: &Favorites| -> Vec<String> {
        f.items
            .iter()
            .filter_map(|item| match item {
                FavItem::Section(s) => Some(s.id.clone()),
                FavItem::Entry(_) => None,
            })
            .collect()
    };
    let repeated = format!("version = 3\n{}{}", section("e2", "One"), section("e2", "Two"));
    let mut f = Favorites::from_toml(&repeated).expect("a repeated section id is renewed");
    let ids = ids_of(&f);
    assert_eq!(ids.len(), 2);
    assert_eq!(f.section("e2").map(|s| s.name.as_str()), Some("One"), "the first holder keeps the id");
    assert_ne!(ids[0], ids[1]);
    assert!(ids.iter().all(|id| valid_id(id)), "{ids:?}");
    assert_eq!(f.section(&ids[1]).map(|s| s.name.as_str()), Some("Two"));
    let next = f.new_section(0, "Next");
    assert!(valid_id(&next) && next != "e2" && next != ids[1], "the counter continues past both: {next}");

    let empty = format!("version = 3\n{}{}", section("", "Empty"), section("e4", "Kept"));
    let mut f = Favorites::from_toml(&empty).expect("an empty section id is renewed");
    let ids = ids_of(&f);
    assert_eq!(ids.len(), 2);
    assert!(ids.contains(&"e4".to_string()), "the id that was valid stays");
    assert!(ids.iter().all(|id| valid_id(id)) && ids[0] != ids[1], "{ids:?}");
    assert_eq!(f.section(&ids[0]).map(|s| s.name.as_str()), Some("Empty"));
    assert_eq!(f.new_section(9, "N"), "e6", "above the renewed id and e4");
    assert!(Favorites::from_toml(&f.to_toml()).is_ok_and(|again| ids_of(&again) == ids_of(&f)));

    for bad in ["r1", "p1", "../x", "e01", "e0", "e", "e1/", "E1", "e1234567890", " e1"] {
        let text = format!("version = 3\n{}", section(bad, "Bad"));
        match Favorites::from_toml(&text) {
            Err(Damaged(why)) => assert!(!why.is_empty(), "{bad}: no reason given"),
            Ok(read) => panic!("{bad} was read as {:?}", ids_of(&read)),
        }
    }

    let last = format!("version = 3\n{}", section("e999999999", "Last"));
    assert!(Favorites::from_toml(&last).is_err(), "no room for a new section");
    let room = format!("version = 3\n{}", section("e999999998", "Room"));
    let mut f = Favorites::from_toml(&room).expect("one id remains");
    assert_eq!(f.new_section(0, "Last"), "e999999999");
}
```

### The star in the bar

The star applies (`starrable`) only where the active viewer is a web
page whose address, as the navigator holds it, can be starred, while the
bar shows an address: not with nothing shown, a terminal, the launcher,
an error page over a page, or a `data:`, `blob:` or `about:blank` page
(the settings, once a page in a row, are a panel now, D198); and it is filled (`starred`) when that address,
fragment or not, is a favorite. This fails if the star can be pressed
where it does nothing, or shows the wrong state.

```rust
#[test]
fn the_star_applies_to_a_web_page_and_shows_whether_it_is_a_favorite() {
    let shown = |ui: &mut Ui, url: &str| {
        assert!(ui.rows.set_url("p2", url) || ui.rows.page("p2").is_some_and(|p| p.url == url));
        let s = ui.bar(BarPage { url: url.into(), ..BarPage::default() }, false, false).unwrap();
        (s.starrable, s.starred)
    };
    let star = |s: ChromeState| (s.starrable, s.starred);
    let mut ui = sample_ui();
    assert_eq!(star(ui.bar(BarPage::default(), false, false).unwrap()), (false, false), "nothing shown");
    assert!(ui.rows.select("r4"));
    assert_eq!(shown(&mut ui, "https://p2.example/a#x"), (true, false));
    ui.favorites.add("https://p2.example/a", "P2");
    assert_eq!(shown(&mut ui, "https://p2.example/a#y"), (true, true), "the fragment is ignored");
    assert_eq!(shown(&mut ui, "file:///tmp/x.html"), (true, false), "a local file");
    for url in ["data:text/html,x", "blob:https://p2.example/x", "about:blank"] {
        assert_eq!(shown(&mut ui, url), (false, false), "{url}");
    }
    assert!(ui.rows.set_url("p2", "https://p2.example/a"));
    assert_eq!(star(ui.bar(BarPage::default(), false, false).unwrap()), (false, false), "the bar shows no address");
    let refused = BarPage { url: "https://p2.example/a".into(), refused: true, can_reload: true, ..BarPage::default() };
    assert_eq!(star(ui.bar(refused, false, false).unwrap()), (false, false), "an error page");
    assert!(ui.rows.select("r1"));
    assert_eq!(star(ui.bar(BarPage { folder: "~".into(), ..BarPage::default() }, false, false).unwrap()), (false, false), "a terminal");
    ui.rows.new_launcher();
    assert_eq!(star(ui.bar(BarPage::default(), false, false).unwrap()), (false, false), "the launcher");
}
```

The star's toggle (`Ui::toggle_favorite`) stars the focused page's
address with the title it reported at that address, and unstars it the
second time; where the bar said the star doesn't apply it changes
nothing. The menu item applies where the star does and says what it will
do. Right after a navigation, before the new page has reported its
title, the old page's title is not taken: the favorite has none (M6
T16's review); a change of fragment alone keeps the title. This fails if
the toggle stars an address with another page's title, or the item
disagrees with the star.

```rust
#[test]
fn the_toggle_stars_the_focused_page_with_its_own_title() {
    let mut ui = sample_ui();
    assert_eq!(ui.toggle_favorite(), None, "nothing sent to the bar yet");
    assert!(ui.rows.select("r4"));
    assert!(ui.rows.set_url("p2", "https://p2.example/a#x"));
    assert!(ui.rows.set_title("p2", "Page A"));
    ui.title_seen("p2");
    ui.bar(BarPage { url: "https://p2.example/a#x".into(), ..BarPage::default() }, false, false);
    let item = |ui: &Ui| items(ui, System::Mac)[&Command::ToggleFavorite].clone();
    assert!(item(&ui).enabled);
    assert_eq!(item(&ui).title, "Add to Favorites");
    assert_eq!(ui.toggle_favorite(), Some(("https://p2.example/a".to_string(), true)));
    assert_eq!(one_page(&ui.favorites), [Favorite { url: "https://p2.example/a".into(), title: "Page A".into() }]);
    ui.bar(BarPage { url: "https://p2.example/a#x".into(), ..BarPage::default() }, false, false);
    assert_eq!(item(&ui).title, "Remove from Favorites");
    assert_eq!(ui.toggle_favorite(), Some(("https://p2.example/a".to_string(), false)));
    assert!(one_page(&ui.favorites).is_empty());

    assert!(ui.rows.set_url("p2", "https://p2.example/a#elsewhere"));
    ui.bar(BarPage { url: "https://p2.example/a#elsewhere".into(), ..BarPage::default() }, false, false);
    assert_eq!(ui.toggle_favorite(), Some(("https://p2.example/a".to_string(), true)));
    assert_eq!(one_page(&ui.favorites)[0].title, "Page A", "a fragment's change keeps the title");
    assert!(ui.favorites.remove("https://p2.example/a"));

    assert!(ui.rows.set_url("p2", "https://p2.example/b"));
    ui.bar(BarPage { url: "https://p2.example/b".into(), ..BarPage::default() }, false, false);
    assert_eq!(ui.toggle_favorite(), Some(("https://p2.example/b".to_string(), true)));
    assert_eq!(
        one_page(&ui.favorites),
        [Favorite { url: "https://p2.example/b".into(), title: String::new() }],
        "page A's title is not page B's"
    );
    ui.title_seen("p2");
    assert!(ui.favorites.remove("https://p2.example/b"));
    ui.bar(BarPage { url: "https://p2.example/b".into(), ..BarPage::default() }, false, false);
    assert_eq!(ui.toggle_favorite(), Some(("https://p2.example/b".to_string(), true)));
    assert_eq!(one_page(&ui.favorites)[0].title, "Page A", "the title reported at b is taken (the same text here)");

    assert!(ui.rows.select("r1"));
    ui.bar(BarPage { folder: "~".into(), ..BarPage::default() }, false, false);
    assert!(!item(&ui).enabled, "greyed on a terminal");
    assert_eq!(ui.toggle_favorite(), None, "and does nothing there");
}
```

A launcher's ask is done only for an address in the list
(`Ui::favorite_asked`): opening one answers it, removing one takes it
off; an address not in the list, though well formed (it passed
`parse_launcher`), opens nothing and removes nothing. The launcher's
state holds the list. This fails if a launcher can open or change anything
outside the list.

```rust
#[test]
fn a_launcher_acts_only_on_a_favorite_in_the_list() {
    let mut ui = sample_ui();
    ui.favorites.add("https://a.example/", "A");
    let open = |url: &str| LauncherMessage::OpenFavorite { url: url.into() };
    let remove = |url: &str| LauncherMessage::RemoveFavorite { url: url.into() };
    assert_eq!(ui.favorite_asked(&open("https://b.example/")), None);
    assert_eq!(ui.favorite_asked(&remove("https://b.example/")), None);
    assert_eq!(one_page(&ui.favorites).len(), 1, "nothing removed");
    assert_eq!(ui.favorite_asked(&LauncherMessage::Search {}), None);
    assert_eq!(ui.favorite_asked(&open("https://a.example/")), Some(Asked::Open(vec!["https://a.example/".into()])));
    let state = ui.launcher();
    assert_eq!(state.favorites.items.len(), 1);
    assert_eq!(state.favorites.items[0].urls, ["https://a.example/"]);
    assert!(state.favorites.sections.is_empty());
    assert_eq!(ui.favorite_asked(&remove("https://a.example/")), Some(Asked::Removed));
    assert!(one_page(&ui.favorites).is_empty());
    assert!(ui.launcher().favorites.items.is_empty(), "empty only when none");
    assert_eq!(ui.favorite_asked(&open("https://a.example/")), None, "gone, so not opened");
}
```

The launcher's state is every favorite, in the Favorites tab's order,
lanes included and sections named where the tab puts them (`at` is the
index in `items` where the section's favorites start). A lane is one
item of its pages, and a collapsed section is still listed, so the
launcher can show it. With no favorite the items are empty, even when a
section is left; a lane alone is not empty. This fails if a lane is
left out, a section is unnamed, or the list is called empty while a
favorite remains.

```rust
#[test]
fn the_launcher_lists_every_favorite_with_its_sections() {
    let mut ui = sample_ui();
    assert!(ui.launcher().favorites.items.is_empty(), "empty only when none");
    let (a, b, c) = ("https://a.example/", "https://b.example/x", "https://c.example/");
    ui.favorites.add(a, "A");
    assert_eq!(ui.favorites.toggle_lane(&[(a.into(), "A".into()), (b.into(), "Bee".into())]), Some(true));
    ui.favorites.add(c, "");
    let work = ui.favorites.new_section(1, "Work");
    assert!(ui.favorites.move_entry(&[a.into(), b.into()], Some(&work), 0));
    ui.favorites.new_section(3, "Later");
    assert!(ui.favorites.set_collapsed(&work, true), "collapsed, and still listed");
    let state = ui.launcher();
    assert_eq!(state.favorites.filter, "");
    assert_eq!(state.favorites.total, 3, "the lane counts");
    assert!(one_page(&ui.favorites).len() < state.favorites.items.len(), "lanes are not the star's one-page list");
    let urls: Vec<Vec<&str>> = state.favorites.items.iter().map(|i| i.urls.iter().map(String::as_str).collect()).collect();
    assert_eq!(urls, [vec![a], vec![a, b], vec![c]]);
    assert_eq!(state.favorites.items[1].section, work);
    assert_eq!(state.favorites.items[1].pages.iter().map(|p| p.title.as_str()).collect::<Vec<_>>(), ["A", "Bee"]);
    assert_eq!(state.favorites.items[0].section, "");
    assert_eq!(state.favorites.items[2].pages[0].title, c, "an untitled page is named by its address");
    let sections: Vec<(&str, usize, bool)> = state.favorites.sections.iter().map(|s| (s.name.as_str(), s.at, s.collapsed)).collect();
    assert_eq!(sections, [("Work", 1, true), ("Later", 3, false)]);
    let open = LauncherMessage::OpenLane { urls: vec![a.into(), b.into()] };
    assert_eq!(ui.favorite_asked(&open), Some(Asked::Open(vec![a.into(), b.into()])));
    assert_eq!(ui.favorite_asked(&LauncherMessage::OpenFavorite { url: b.into() }), None, "a page of the lane is not the lane");
    assert_eq!(ui.favorite_asked(&LauncherMessage::RemoveLane { urls: vec![a.into(), b.into()] }), Some(Asked::Removed));
    assert_eq!(ui.launcher().favorites.items.len(), 2, "the lane is gone; the pages remain");
    assert!(ui.favorites.remove(a) && ui.favorites.remove(c));
    let left = ui.launcher().favorites;
    assert!(left.items.is_empty(), "empty only when no favorite remains");
    assert_eq!(left.sections.len(), 2, "the empty sections stay, in order");
}
```

### The messages

The bar's star sends `toggle-favorite`, naming nothing. The launcher may
ask to open or remove a favorite by its address, which must be one the
list could hold, in its starred form: not a `javascript:` or `data:`
address, not one with a fragment, not text, and with no other field.
Neither the bar nor the pane can send the launcher's. This fails if a
message can carry an address the list can't hold, or a field beside it.

```rust
#[test]
fn the_favorites_messages_are_closed_and_their_addresses_checked() {
    assert_eq!(parse(r#"{"type":"toggle-favorite"}"#), Some(ChromeMessage::ToggleFavorite {}));
    assert_eq!(parse(r#"{"type":"toggle-favorite","url":"https://a.example/"}"#), None, "it names nothing");
    let url = "https://a.example/";
    assert_eq!(
        parse_launcher(r#"{"type":"open-favorite","url":"https://a.example/"}"#),
        Some(LauncherMessage::OpenFavorite { url: url.into() })
    );
    assert_eq!(
        parse_launcher(r#"{"type":"remove-favorite","url":"https://a.example/"}"#),
        Some(LauncherMessage::RemoveFavorite { url: url.into() })
    );
    let lane = vec!["https://a.example/".to_string(), "https://b.example/".to_string()];
    assert_eq!(
        parse_launcher(r#"{"type":"open-lane","urls":["https://a.example/","https://b.example/"]}"#),
        Some(LauncherMessage::OpenLane { urls: lane.clone() })
    );
    assert_eq!(
        parse_launcher(r#"{"type":"remove-lane","urls":["https://a.example/","https://b.example/"]}"#),
        Some(LauncherMessage::RemoveLane { urls: lane })
    );
    for raw in [
        r#"{"type":"open-favorite","urls":["https://a.example/"]}"#,
        r#"{"type":"open-favorite","url":"javascript:alert(1)"}"#,
        r#"{"type":"open-favorite","url":"data:text/html,x"}"#,
        r#"{"type":"open-favorite","url":"https://a.example/#f"}"#,
        r#"{"type":"open-favorite","url":"a.example"}"#,
        r#"{"type":"open-favorite"}"#,
        r#"{"type":"open-favorite","url":1}"#,
        r#"{"type":"open-favorite","url":"https://a.example/","row":"e1"}"#,
        r#"{"type":"remove-favorite","url":"about:blank"}"#,
        r#"{"type":"open-lane","urls":["https://a.example/"]}"#,
        r#"{"type":"open-lane","urls":["javascript:alert(1)","https://a.example/"]}"#,
        r#"{"type":"open-lane","url":"https://a.example/"}"#,
        r#"{"type":"remove-lane","urls":["https://a.example/","https://b.example/","https://c.example/","https://d.example/"]}"#,
    ] {
        assert_eq!(parse_launcher(raw), None, "{raw}");
    }
    assert_eq!(parse(r#"{"type":"open-favorite","url":"https://a.example/"}"#), None, "not the bar's");
    assert_eq!(parse_pane(r#"{"type":"remove-favorite","url":"https://a.example/"}"#), None, "not the pane's");
}
```

## The pane's tabs (M6 T36)

These check the pane's three tabs (`ui.md`, "The pane's History and
Favorites tabs", the Human's ruling of 2026-11-25): the tab kept over a
restart, favorites that are whole lanes, a lane opened from an item, the
history kept in memory, its items by day, the days' and times' words,
the filter, the paging, what the pane is sent, removing items, and the
tabs' messages.

`at` is a time in Unix seconds from a date and a time in UTC, for the
tests to write days by (`rfc3339`'s inverse, `unix_of`, through a TOML
date-time).

```rust
fn at(when: &str) -> u64 {
    let t: toml::value::Datetime = when.parse().expect("a TOML date-time");
    unix_of(&t).expect("a full date-time")
}
```

### The tab is kept over a restart

The navigator's file keeps the tab shown (`tab`, left out while it is
Open), and a relaunch shows it (the Human's ruling: nothing changes over
a restart); a tab that isn't one of the three reads as Open, the rest of
the file kept; a trial of the rows keeps it too. This fails if the tab is
lost, or a bad one costs the rows.

```rust
#[test]
fn the_tab_is_saved_and_read_back() {
    let mut n = Navigator::from_rows(vec![row("e2", page("e1", Kind::Page), None), row("e4", page("e3", Kind::Terminal), None)]);
    assert_eq!(n.tab(), Tab::Open);
    assert!(!n.to_toml().contains("tab ="), "Open is left out");
    assert!(n.set_tab(Tab::History));
    assert!(!n.set_tab(Tab::History), "no change");
    let text = n.to_toml();
    assert!(text.contains("tab = \"history\""), "{text}");
    let back = Navigator::from_toml(&text).expect("reads");
    assert_eq!(back.tab(), Tab::History);
    assert_eq!(back.rows().len(), n.rows().len());
    assert_eq!(n.trial().tab(), Tab::History);
    for bad in ["tab = \"downloads\"", "tab = 3", "tab = { x = 1 }"] {
        let odd = text.replace("tab = \"history\"", bad);
        let read = Navigator::from_toml(&odd).unwrap_or_else(|e| panic!("{bad}: {e:?}"));
        assert_eq!(read.tab(), Tab::Open, "{bad}");
        assert_eq!(read.rows().len(), n.rows().len(), "{bad}: the rows kept");
    }
    n.set_tab(Tab::Favorites);
    assert_eq!(Navigator::from_toml(&n.to_toml()).unwrap().tab(), Tab::Favorites);
}
```

### Favorites that are lanes

A lane of two or three pages that can be starred is one favorite,
toggled whole, by its addresses in their starred form and in their
order; a page alone, a lane of four, or a lane holding an address that
can't be starred is none. A lane and a page of it are two favorites:
the star's toggle and the launcher's list leave lanes alone. `find`,
`remove_entry` and `move_entry` name any favorite by its addresses; a
place past the end is the end. This fails if a lane is a page's
favorite, or a lane's order is lost.

```rust
#[test]
fn a_lane_is_one_favorite_of_its_pages_in_order() {
    let pages = |urls: &[&str]| -> Vec<(String, String)> { urls.iter().map(|u| (u.to_string(), format!("T {u}"))).collect() };
    let urls = |list: &[&str]| -> Vec<String> { list.iter().map(|u| u.to_string()).collect() };
    let (a, b, c) = ("https://a.example/", "https://b.example/x#frag", "file:///tmp/c.html");
    let mut f = Favorites::default();
    assert!(f.add(a, "A"));
    assert_eq!(f.toggle_lane(&pages(&[a])), None, "a page alone is the star's");
    assert_eq!(f.toggle_lane(&pages(&[a, b, c, a])), None, "four pages");
    assert_eq!(f.toggle_lane(&pages(&[a, "about:blank"])), None, "a page that can't be starred");
    assert_eq!(f.toggle_lane(&pages(&[a, b])), Some(true));
    assert_eq!(f.entries().len(), 2);
    let lane = urls(&[a, "https://b.example/x"]);
    assert!(f.contains_lane(&lane));
    assert!(f.contains_lane(&urls(&[a, b])), "the fragment is dropped");
    assert!(!f.contains_lane(&urls(&["https://b.example/x", a])), "another order is another lane");
    assert!(!f.contains_lane(&urls(&[a])), "a page is no lane");
    assert_eq!(f.find(&lane).map(|e| e.iter().map(|p| p.title.as_str()).collect::<Vec<_>>()), Some(vec!["T https://a.example/", "T https://b.example/x#frag"]));
    assert_eq!(one_page(&f), [Favorite { url: a.into(), title: "A".into() }], "the page stays a one-page favorite; the lane is another");
    assert!(f.contains(a), "the page is still its own favorite");
    assert_eq!(f.toggle(a, "A"), Some(false), "the star takes off the page, not the lane");
    assert!(f.contains_lane(&lane));
    assert_eq!(f.toggle_lane(&pages(&[a, b, c])), Some(true), "three is another lane");
    assert!(f.add(c, "C"));
    let order = |f: &Favorites| f.entries().iter().map(|e| e.len()).collect::<Vec<_>>();
    assert_eq!(order(&f), [2, 3, 1]);
    assert!(f.move_entry(&urls(&[c]), None, 0));
    assert_eq!(order(&f), [1, 2, 3]);
    assert!(f.move_entry(&lane, None, 9), "past the end is the end");
    assert_eq!(order(&f), [1, 3, 2]);
    assert!(!f.move_entry(&lane, None, 2), "already there");
    assert!(!f.move_entry(&urls(&[b]), None, 0), "not in the list");
    assert!(f.remove_entry(&lane));
    assert!(!f.remove_entry(&lane));
    assert_eq!(f.toggle_lane(&pages(&[a, b, c])), Some(false), "toggled off");
    assert_eq!(order(&f), [1]);
}
```

Add Lane to Favorites (`Ui::toggle_lane_favorite`) stars the selected
lane, all its pages, each with the title it reported at its address, and
its menu item says so, and Remove Lane from Favorites once it is one; on
a lane of one, a lane holding a terminal, or nothing selected, it is
greyed and does nothing. This fails if a lane is starred without one of
its pages, or the item disagrees with the list.

```rust
#[test]
fn the_selected_lane_is_starred_whole() {
    let mut ui = sample_ui();
    let item = |ui: &Ui| items(ui, System::Linux)[&Command::ToggleLaneFavorite].clone();
    assert!(!item(&ui).enabled, "nothing selected");
    assert_eq!(ui.toggle_lane_favorite(), None);
    assert!(ui.rows.select("r4"));
    assert!(!item(&ui).enabled, "a lane of one is the star's");
    assert!(ui.rows.select("r2"));
    ui.title_seen("e1");
    assert!(item(&ui).enabled);
    assert_eq!(item(&ui).title, "Add Lane to Favorites");
    let lane = vec!["https://e1.example/".to_string(), "https://e2.example/".to_string()];
    assert_eq!(ui.toggle_lane_favorite(), Some((lane.clone(), true)));
    let titles: Vec<&str> = ui.favorites.find(&lane).unwrap().iter().map(|f| f.title.as_str()).collect();
    assert_eq!(titles, ["e1", ""], "e2 reported no title at its address");
    assert_eq!(item(&ui).title, "Remove Lane from Favorites");
    assert!(one_page(&ui.favorites).is_empty(), "no one-page favorite");
    assert_eq!(ui.toggle_lane_favorite(), Some((lane, false)));
    assert!(ui.favorites.entries().is_empty());

    let mut mixed = Ui::new(Navigator::from_rows(vec![row("x1", page("x2", Kind::Page), Some(page("x3", Kind::Terminal)))]), String::new());
    assert!(mixed.rows.select("x1"));
    assert!(!items(&mixed, System::Mac)[&Command::ToggleLaneFavorite].enabled, "a lane holding a terminal");
    assert_eq!(mixed.toggle_lane_favorite(), None);
}
```

A drop on the Favorites tab (`favorite-drop`) parses as the page or lane
it names, and is refused when the id is not one the rows give. It only
adds: a page, a lane of one (its page), or a lane of two or three, and
only by the star's rule (`favorite_of`): an error page, a `data:` or
`about:` address, a terminal or the launcher, or a lane that holds one
of those, is refused. A second drop of the same one changes nothing.
The lane menu's `command` names its row. An unknown row, or a lane of
one, changes nothing, including a lane that is already selected. The
pane's `can_add_favorite` is that same rule, and false once the page or
lane is already a favorite. This fails if a drop removes a favorite, an
unknown id is starred, or the highlight would light for a drop Rust
refuses.

```rust
#[test]
fn a_drop_on_the_favorites_tab_only_adds() {
    assert_eq!(parse_pane(r#"{"type":"favorite-drop","id":"e2"}"#), Some(PaneMessage::FavoriteDrop { id: "e2".into() }));
    assert_eq!(parse_pane(r#"{"type":"favorite-drop","id":"e2","extra":1}"#), None);
    assert_eq!(parse_pane(r#"{"type":"favorite-drop","id":"not-an-id"}"#), None, "refused: not an id");
    assert_eq!(parse_pane(r#"{"type":"favorite-drop"}"#), None);
    assert_eq!(
        parse_pane(r#"{"type":"command","command":"toggle-lane-favorite","row":"e2"}"#),
        Some(PaneMessage::Command { command: Command::ToggleLaneFavorite, row: "e2".into() })
    );
    assert_eq!(parse_pane(r#"{"type":"command","command":"toggle-lane-favorite"}"#), None, "the row is required");
    assert_eq!(parse_pane(r#"{"type":"command","command":"toggle-lane-favorite","row":"lane"}"#), None, "not an id");
    assert_eq!(parse_pane(r#"{"type":"command","command":"new-row","row":"e2"}"#), None, "the lane menu sends only its command");

    let mut ui = Ui::new(three(), String::new());
    assert_eq!(ui.favorite_drop("missing"), None, "not in the rows");
    assert_eq!(ui.favorite_drop("s2"), None, "a section is not a lane");
    let lane = vec!["https://a1.example/".to_string(), "https://a2.example/".to_string(), "https://a3.example/".to_string()];
    assert_eq!(ui.favorite_drop("t1"), Some(DroppedFavorite::Lane(lane.clone())));
    assert_eq!(ui.favorite_drop("t1"), None, "already a favorite lane");
    assert!(ui.favorites.contains_lane(&lane));
    assert_eq!(ui.favorite_drop("b1"), Some(DroppedFavorite::Page("https://b1.example/".into())));
    assert_eq!(ui.favorite_drop("t2"), None, "a lane of one, its page already a favorite");
    assert_eq!(ui.favorite_drop("t4"), Some(DroppedFavorite::Page("https://d1.example/".into())));
    assert_eq!(ui.favorite_drop("d1"), None, "the page, already added by its lane");

    let mut term = sample_ui();
    let shown = term.pane(|_| false);
    assert!(!shown.rows[0].can_add_favorite && !shown.rows[0].pages[0].can_add_favorite, "a terminal");
    assert_eq!(term.favorite_drop("p1"), None, "a terminal");
    assert_eq!(term.favorite_drop("r1"), None, "a lane of one terminal");
    assert_eq!(term.favorite_drop("nope"), None);
    let mut mixed = Ui::new(Navigator::from_rows(vec![row("x1", page("x2", Kind::Page), Some(page("x3", Kind::Terminal)))]), String::new());
    assert_eq!(mixed.favorite_drop("x1"), None, "a lane holding a terminal");
    assert_eq!(mixed.favorite_drop("x3"), None);
    assert_eq!(mixed.favorite_drop("x2"), Some(DroppedFavorite::Page("https://x2.example/".into())));
    assert_eq!(mixed.favorite_drop("x2"), None, "already a favorite");

    ui.rows.select("t3");
    let other = vec!["https://c1.example/".to_string(), "https://c2.example/".to_string()];
    assert_eq!(ui.toggle_lane_favorite_row("missing"), None);
    assert!(!ui.favorites.contains_lane(&other), "an unknown row does not star the selected lane");
    assert!(ui.favorites.contains_lane(&lane), "the lane already starred stays");
    assert_eq!(ui.toggle_lane_favorite_row("t2"), None, "a lane of one");
    assert!(!ui.favorites.contains_lane(&other));
    assert_eq!(ui.toggle_lane_favorite_row("t3"), Some((other.clone(), true)));
    assert!(ui.favorites.contains_lane(&lane), "the named row, not some other lane");

    let mut erred = Ui::new(three(), String::new());
    erred.set_error("a2", Some(error_pill(&load_refusal("https://a2.example/", Failure::CantConnect, "down"))));
    assert_eq!(erred.favorite_drop("a2"), None, "an error page");
    assert_eq!(erred.favorite_drop("t1"), None, "a lane that holds an error page");
    assert!(erred.rows.set_url("d1", "data:text/html,hi"));
    assert_eq!(erred.favorite_drop("d1"), None, "a data address");
    assert!(erred.rows.set_url("d1", "about:blank"));
    assert_eq!(erred.favorite_drop("d1"), None, "an about page");
    let pane = erred.pane(|_| false);
    let page_flag = |id: &str| pane.rows.iter().flat_map(|r| &r.pages).find(|p| p.id == id).unwrap().can_add_favorite;
    let row_flag = |id: &str| pane.rows.iter().find(|r| r.id == id).unwrap().can_add_favorite;
    assert!(!page_flag("a2") && !row_flag("t1"), "the error page and its lane");
    assert!(page_flag("b1") && row_flag("t2"), "a page the star could add");
    assert!(page_flag("c1") && row_flag("t3"), "a lane of two");
    assert!(!page_flag("d1") && !row_flag("t4"), "about:blank, a lane of one");
    assert!(erred.favorites.add("https://b1.example/", ""));
    let pane = erred.pane(|_| false);
    assert!(!pane.rows.iter().flat_map(|r| &r.pages).any(|p| p.id == "b1" && p.can_add_favorite), "already a favorite");
    assert!(!pane.rows.iter().any(|r| r.id == "t2" && r.can_add_favorite), "its lane of one neither");

    let launch = Ui::new(Navigator::from_rows(vec![row("l1", page("l2", Kind::Launcher), None)]), String::new());
    let pane = launch.pane(|_| false);
    assert!(!pane.rows[0].can_add_favorite && !pane.rows[0].pages[0].can_add_favorite, "a launcher");
}
```

### An item opens as a new lane

`fill` makes New's launcher the item's lane: its first address in the
launcher's place and the others after it in the same row, a new lane
placed as New places one and selected, never an open lane replaced; at
most three pages; only a launcher, and only with an address. This fails
if an item replaces a lane, or a favorite lane opens as lanes of one.

```rust
#[test]
fn an_item_opens_as_one_new_lane() {
    let mut n = sample();
    assert!(n.select("r4"));
    let before = n.rows().len();
    let id = n.new_launcher();
    let urls: Vec<String> = ["https://a.example/", "https://b.example/", "https://c.example/", "https://d.example/"].iter().map(|u| u.to_string()).collect();
    assert!(n.fill(&id, &urls[..3]));
    assert_eq!(n.rows().len(), before + 1, "one new lane");
    assert!(matches!(&n.items()[0], Item::Row(r) if r.pages[0].id == id), "a favorite lane is first");
    assert!(n.items().iter().position(|i| matches!(i, Item::Section(_))).unwrap() > 0, "before the first section");
    let row = n.rows().into_iter().find(|r| r.pages[0].id == id).unwrap().clone();
    assert_eq!(n.selected(), Some(row.id.as_str()), "selected, as New's is");
    assert_eq!(row.pages.iter().map(|p| p.url.as_str()).collect::<Vec<_>>(), &urls[..3]);
    assert!(row.pages.iter().all(|p| p.kind == Kind::Page && p.title.is_empty()));
    assert_eq!(n.focused_page().map(|p| p.id.as_str()), Some(id.as_str()), "the first page has the focus");
    assert_eq!(n.page("p2").map(|p| p.url.as_str()), Some("https://p2.example/"), "the lane that was shown is as it was");
    assert!(!n.fill(&id, &urls), "a web page now, not a launcher");
    assert!(!n.fill("p2", &urls), "never an open page");
    let id = n.new_launcher();
    assert!(!n.fill(&id, &[]), "no address");
    assert!(n.fill(&id, &urls), "four given");
    assert_eq!(n.rows().into_iter().find(|r| r.pages[0].id == id).unwrap().pages.len(), MAX_PAGES, "three taken");
    let history = n.new_launcher();
    assert!(n.fill(&history, &urls[..1]), "a history item is one address, opened the same way");
    assert!(matches!(&n.items()[0], Item::Row(r) if r.pages[0].id == history), "a history item is first");
}
```

### A lane favorite replaces the launcher it was opened from

`place_lane` turns that launcher's row into the lane: the same row id, in
the same place and the same section, its pages the addresses in order, at
most three. The launcher's page keeps its id; each further page is a new
id. An address `address_only` refuses is left out before the row is
filled (a favorite is never a search, D215), and a fourth kept address is left out too. The row stays selected
and its first page is focused. This fails if the lane is a new row, the
pages are out of order, or a refused address is opened.

```rust
#[test]
fn a_lane_favorite_replaces_the_launcher_it_was_opened_from() {
    let mut items = sample_items();
    let launcher = Page { id: "p5".into(), title: String::new(), url: String::new(), kind: Kind::Launcher, zoom: None };
    let Item::Section(local) = &mut items[2] else { panic!("the sample's section") };
    local.rows.insert(1, row("r5", launcher, None));
    let mut n = Navigator::from_items(items);
    assert!(n.select("r5"));
    let before = row_ids(&n);
    let asked = ["https://a.example/", "not an address", "https://b.example/", "https://c.example/", "https://d.example/"];
    let urls: Vec<String> = asked.iter().filter_map(|u| address_only(u, true).ok()).collect();
    assert_eq!(urls.len(), 4, "the address that is not one is left out");
    assert!(urls.iter().all(|u| u.starts_with("https://")));
    assert!(n.place_lane("p5", &urls));
    assert_eq!(row_ids(&n), before, "the same rows, in the same places");
    assert_eq!(section_of(&n, "r5").as_deref(), Some("s1"));
    let row = get(&n, "r5").clone();
    assert_eq!(row.pages.iter().map(|p| p.url.as_str()).collect::<Vec<_>>(), &urls[..3]);
    assert_eq!(page_ids(&row), ["p5", "e4", "e5"]);
    assert!(row.pages.iter().all(|p| p.kind == Kind::Page && p.title.is_empty()));
    assert!(row.pages.iter().all(|p| !p.url.contains("not an address")));
    assert_eq!(n.selected(), Some("r5"));
    assert_eq!(focused(&n).as_deref(), Some("p5"));
    let kept = n.items().to_vec();
    assert!(!n.place_lane("p5", &urls), "a web page now, not a launcher");
    assert!(!n.place_lane("p2", &urls), "never an open page");
    assert!(!n.place_lane("p5", &[]), "no address");
    assert_eq!(n.items(), kept.as_slice());
}
```

A launcher that shares its row keeps the other pages. The lane starts at
the launcher's index and takes only the room left, so a launcher second
in a pair and a lane of three leaves three pages: the other page first,
then the lane's first two, focused on the launcher's index. A launcher
first in a pair and a lane of two leaves the lane's two pages, then the
other page. This fails if the lane is appended past `MAX_PAGES`, or the
focus stays on the row's first page when the launcher is not first.

```rust
#[test]
fn a_lane_takes_the_launchers_place_when_the_row_is_shared() {
    let urls = |n: &[&str]| n.iter().map(|u| (*u).to_string()).collect::<Vec<_>>();
    let mut n = Navigator::from_rows(vec![row("pair", page("keep", Kind::Page), Some(page("launch", Kind::Launcher)))]);
    assert!(n.place_lane("launch", &urls(&["https://a.example/", "https://b.example/", "https://c.example/"])));
    let shared = get(&n, "pair").clone();
    assert_eq!(shared.pages.len(), MAX_PAGES, "the other page counts against the room");
    assert_eq!(page_ids(&shared), ["keep", "launch", "e1"]);
    assert_eq!(shared.pages.iter().map(|p| p.url.as_str()).collect::<Vec<_>>(), ["https://keep.example/", "https://a.example/", "https://b.example/"]);
    assert_eq!((n.selected(), focus(&n), focused(&n).as_deref()), (Some("pair"), 1, Some("launch")));

    let mut n = Navigator::from_rows(vec![row("pair", page("launch", Kind::Launcher), Some(page("keep", Kind::Page)))]);
    assert!(n.place_lane("launch", &urls(&["https://a.example/", "https://b.example/"])));
    let shared = get(&n, "pair").clone();
    assert_eq!(page_ids(&shared), ["launch", "e1", "keep"]);
    assert_eq!(shared.pages.iter().map(|p| p.url.as_str()).collect::<Vec<_>>(), ["https://a.example/", "https://b.example/", "https://keep.example/"]);
    assert_eq!((n.selected(), focus(&n), focused(&n).as_deref()), (Some("pair"), 0, Some("launch")));
}
```

### The history is kept in memory

The visits the file holds are read at launch, with their titles and
times, in the file's order, and each visit written since is kept too;
`clear` empties the list as it removes the file. A damaged file's visits
aren't read. `unix_of` is `rfc3339`'s inverse, and reads an offset
date-time other than UTC by its offset. This fails if the History tab
could miss a visit written, or show one cleared.

```rust
#[test]
fn the_visits_are_read_at_launch_and_kept_as_written() {
    let dir = folder("history-kept");
    let text = format!(
        "version = 1\n\n[[visit]]\nurl = \"https://a.example/\"\ntitle = \"A\"\ntime = {}\n\n[[visit]]\nurl = \"file:///tmp/b.html\"\ntime = 2026-11-24T10:00:00+01:00\n",
        rfc3339(1_795_428_930)
    );
    std::fs::write(dir.join("history.toml"), &text).unwrap();
    let (mut history, aside) = History::open(&dir);
    assert!(aside.is_none());
    assert_eq!(
        history.visits(),
        [
            Visit { url: "https://a.example/".into(), title: Some("A".into()), at: 1_795_428_930 },
            Visit { url: "file:///tmp/b.html".into(), title: None, at: at("2026-11-24T09:00:00Z") },
        ]
    );
    assert!(matches!(history.commit("e1", "https://c.example/", true, 1_795_500_000), Appended::Nothing));
    assert_eq!(history.visits().len(), 2, "a visit waiting isn't shown yet");
    assert!(matches!(history.title("e1", "C"), Appended::Written(_)));
    assert_eq!(history.visits().last(), Some(&Visit { url: "https://c.example/".into(), title: Some("C".into()), at: 1_795_500_000 }));
    history.clear().unwrap();
    assert!(history.visits().is_empty());
    for secs in [0, 951_868_799, 4_107_542_400, 1_795_428_930] {
        assert_eq!(at(&rfc3339(secs)), secs);
    }
    let _ = std::fs::remove_dir_all(&dir);

    let dir = folder("history-kept-damaged");
    std::fs::write(dir.join("history.toml"), "version = 1\n[[visit]]\nurl = \"https://a.example/\"\n").unwrap();
    let (history, aside) = History::open(&dir);
    assert!(aside.is_some() && history.visits().is_empty());
    let _ = std::fs::remove_dir_all(&dir);
}
```

### A history item is an address on a day

The visits are listed newest first, one item per address per local day:
the last visit's time, and the title of the last that has one. A day is
the user's, by the offset given: a visit at 23:30 UTC is the next day
two hours east of UTC. Two visits in one second keep the file's order,
the later first. This fails if a reload makes a second line, two days'
visits make one, or the day is UTC's rather than the user's.

```rust
#[test]
fn the_history_is_one_item_per_address_per_day_newest_first() {
    let v = |url: &str, title: Option<&str>, when: &str| Visit { url: url.into(), title: title.map(str::to_string), at: at(when) };
    let visits = [
        v("https://a.example/", Some("A old"), "2026-11-23T09:00:00Z"),
        v("https://a.example/", Some("A"), "2026-11-24T09:00:00Z"),
        v("https://a.example/", None, "2026-11-24T10:00:00Z"),
        v("https://b.example/", Some("B"), "2026-11-24T23:30:00Z"),
        v("https://c.example/", Some("C"), "2026-11-24T23:30:00Z"),
    ];
    let utc = |_: u64| 0;
    let items = history_items(&visits, &utc);
    let shown: Vec<(&str, Option<&str>, i64)> = items.iter().map(|i| (i.url, i.title, i.day)).collect();
    let day = |d: &str| local_day(at(&format!("{d}T12:00:00Z")), 0);
    assert_eq!(
        shown,
        [
            ("https://c.example/", Some("C"), day("2026-11-24")),
            ("https://b.example/", Some("B"), day("2026-11-24")),
            ("https://a.example/", Some("A"), day("2026-11-24")),
            ("https://a.example/", Some("A old"), day("2026-11-23")),
        ]
    );
    assert_eq!(items[2].at, at("2026-11-24T10:00:00Z"), "the last visit's time, the title of the last that has one");
    let east = |_: u64| 2 * 3_600;
    let items = history_items(&visits, &east);
    assert_eq!(items[0].day, day("2026-11-25"), "23:30 UTC is the next day two hours east");
    assert_eq!(local_day(0, -7_200), -1, "the epoch, two hours west, is the day before");
}
```

### Days and times in words

A day is "Today", "Yesterday", or its weekday, day and month, with the
year when it isn't this year's; a day after today is a date. A time is
the local hour and minute on the 24-hour clock. This fails if a weekday
or a month is off, or the year shows for this year.

```rust
#[test]
fn days_and_times_are_written_for_people() {
    let day = |d: &str| local_day(at(&format!("{d}T12:00:00Z")), 0);
    let today = day("2026-11-25");
    assert_eq!(day_label(today, today), "Today");
    assert_eq!(day_label(day("2026-11-24"), today), "Yesterday");
    assert_eq!(day_label(day("2026-11-23"), today), "Monday 23 November");
    assert_eq!(day_label(day("2026-01-01"), today), "Thursday 1 January");
    assert_eq!(day_label(day("2025-12-31"), today), "Wednesday 31 December 2025");
    assert_eq!(day_label(day("2024-02-29"), today), "Thursday 29 February 2024");
    assert_eq!(day_label(day("2026-11-27"), today), "Friday 27 November", "after today: a date");
    assert_eq!(day_label(0, 0), "Today");
    assert_eq!(day_label(0, 2), "Thursday 1 January");
    assert_eq!(day_label(0, 400), "Thursday 1 January 1970");
    assert_eq!(clock_time(at("2026-11-25T14:05:59Z"), 0), "14:05");
    assert_eq!(clock_time(at("2026-11-25T23:30:00Z"), 3_600), "00:30");
    assert_eq!(clock_time(at("2026-11-25T00:15:00Z"), -3_600), "23:15");
}
```

### The filter

Each word of the filter must be in the item's titles or addresses,
ignoring case; an empty filter matches all, and so does one of only
whitespace. A word with spaces around it still has to be in the item.
This fails if one word is enough, or case matters, or spaces alone
narrow the list.

```rust
#[test]
fn every_word_of_the_filter_is_matched() {
    assert!(matches("", &["anything"]));
    assert!(matches("  ", &[]));
    assert!(matches("   ", &["kept"]), "spaces only");
    assert!(!matches(" x ", &["kept"]), "a word, spaces around it");
    assert!(matches(" x ", &["box"]));
    assert!(matches("DOCS rust", &["https://doc.rust-lang.org/", "Rust Docs"]));
    assert!(matches("lang docs", &["https://doc.rust-lang.org/", "Rust Docs"]), "words in either text");
    assert!(!matches("docs python", &["https://doc.rust-lang.org/", "Rust Docs"]));
    assert!(matches("É", &["é"]), "case beyond ASCII");
}
```

### What the pane is sent for each tab

The pane's state says the tab, and carries the Favorites tab's list on
that tab only, and never the history's, which main adds. The history's
list is the items that match the filter, by day, each day headed, at
most `HISTORY_PAGE` items and `more` while there are more; Show more
adds a page; a new filter starts again at one page and says how many
items the whole history has. A history item's pill is its title (or its
address), its host and time. The favorites' list
is in the user's order, each with its addresses and a pill per page,
and filtered on all of a lane's pages. This fails if a long history is
sent whole, or a list goes to the wrong tab.

```rust
#[test]
fn each_tab_is_sent_its_own_list() {
    let mut ui = sample_ui();
    let state = ui.pane(|_| false);
    assert_eq!((state.tab, state.history.is_none(), state.favorites.is_none()), (Tab::Open, true, true));
    ui.favorites.add("https://p2.example/", "P2");
    assert_eq!(ui.favorites.toggle_lane(&[("https://e1.example/".into(), "E1".into()), ("https://e2.example/".into(), "E2".into())]), Some(true));
    assert!(ui.rows.set_tab(Tab::Favorites));
    let f = ui.pane(|_| false).favorites.expect("the Favorites tab's list");
    assert_eq!(f.total, 2);
    assert_eq!(f.items.iter().map(|i| i.urls.len()).collect::<Vec<_>>(), [1, 2]);
    assert_eq!(f.items[1].pages[0], PaneItemPage { title: "E1".into(), detail: "e1.example".into() });
    assert!(ui.set_filter(Tab::Favorites, "e2"));
    let f = ui.favorites_pane();
    assert_eq!((f.items.len(), f.items[0].urls.len(), f.filter.as_str()), (1, 2, "e2"), "a lane matches on any of its pages");
    assert!(!ui.set_filter(Tab::Open, "x"), "the Open tab has no filter");

    assert!(ui.rows.set_tab(Tab::History));
    assert!(ui.pane(|_| false).history.is_none(), "main adds the history");
    let base = at("2026-11-25T08:00:00Z");
    let mut visits: Vec<Visit> =
        (0..250).map(|n| Visit { url: format!("https://site{n}.example/"), title: None, at: base + n as u64 * 60 }).collect();
    visits.push(Visit { url: "https://e1.example/#top".into(), title: Some("E1 page".into()), at: base - 86_400 });
    let utc = |_: u64| 0;
    let now = at("2026-11-25T18:00:00Z");
    let h = ui.history_pane(&visits, 1, now, &utc);
    assert_eq!((h.total, h.more), (251, true));
    assert_eq!(h.days.len(), 1);
    assert_eq!((h.days[0].label.as_str(), h.days[0].items.len()), ("Today", HISTORY_PAGE));
    assert_eq!(h.days[0].items[0].url, "https://site249.example/", "newest first");
    assert_eq!(
        h.days[0].items[0].page,
        PaneItemPage { title: "https://site249.example/".into(), detail: "site249.example · 12:09".into() },
        "no title: the address; the host and the time"
    );
    ui.more_history();
    ui.more_history();
    let h = ui.history_pane(&visits, 1, now, &utc);
    assert!(!h.more);
    assert_eq!(h.days.iter().map(|d| d.label.as_str()).collect::<Vec<_>>(), ["Today", "Yesterday"]);
    let e1 = &h.days[1].items[0];
    assert_eq!(e1.page.title, "E1 page");
    assert_eq!(e1.day, local_day(base - 86_400, 0), "named by its day, for the pane's messages");
    assert!(ui.set_filter(Tab::History, "site1"));
    let h = ui.history_pane(&visits, 1, now, &utc);
    let shown: usize = h.days.iter().map(|d| d.items.len()).sum();
    assert_eq!((shown, h.more, h.total, h.filter.as_str()), (HISTORY_PAGE, true, 251, "site1"), "a new filter starts at one page again");
    assert!(ui.set_filter(Tab::History, "nothing matches this"));
    let h = ui.history_pane(&visits, 1, now, &utc);
    assert!(h.days.is_empty() && !h.more && h.total == 251);
}
```

### Removing a history item

`remove` takes off every visit to the address on the local day named,
and a visit of it still waiting, and writes the visits left over the
file whole, which reads back as those; another day's visit to it stays;
an item not there changes nothing and writes nothing. With recording off
(a damaged file that couldn't be moved aside) nothing is written. This
fails if a removed visit comes back after a restart, or another day's
goes.

```rust
#[test]
fn a_history_item_is_removed_from_the_file() {
    let dir = folder("history-remove");
    let (mut history, _) = History::open(&dir);
    let utc = |_: u64| 0;
    for (n, (url, when)) in [
        ("https://a.example/", "2026-11-24T09:00:00Z"),
        ("https://a.example/", "2026-11-25T09:00:00Z"),
        ("https://b.example/", "2026-11-25T09:30:00Z"),
        ("https://a.example/", "2026-11-25T10:00:00Z"),
    ]
    .iter()
    .enumerate()
    {
        history.commit(&format!("e{n}"), url, true, at(when));
        assert!(matches!(history.end(&format!("e{n}")), Appended::Written(_)));
    }
    history.commit("e9", "https://a.example/", true, at("2026-11-25T11:00:00Z"));
    let today = local_day(at("2026-11-25T12:00:00Z"), 0);
    let generation = history.generation();
    assert_eq!(generation, 4, "each visit written moves it on");
    assert!(matches!(history.remove("https://c.example/", today, &utc), Saved::Unchanged));
    assert_eq!(history.generation(), generation, "nothing removed, nothing changed");
    assert!(matches!(history.remove("https://a.example/", today, &utc), Saved::Written));
    assert_eq!(history.generation(), generation + 1, "a removal moves it on");
    let left = |h: &History| h.visits().iter().map(|v| (v.url.clone(), rfc3339(v.at))).collect::<Vec<_>>();
    let want = vec![
        ("https://a.example/".to_string(), "2026-11-24T09:00:00Z".to_string()),
        ("https://b.example/".to_string(), "2026-11-25T09:30:00Z".to_string()),
    ];
    assert_eq!(left(&history), want);
    assert!(matches!(history.end("e9"), Appended::Nothing), "the visit waiting went with it");
    let (again, aside) = History::open(&dir);
    assert!(aside.is_none(), "the file written is a history this browser reads");
    assert_eq!(left(&again), want, "read back without them");
    assert!(hist_text(&dir).unwrap().starts_with("version = 1\n"));
    assert!(matches!(history.remove("https://b.example/", today, &utc), Saved::Written));
    assert!(matches!(history.remove("https://a.example/", today - 1, &utc), Saved::Written));
    assert!(history.visits().is_empty());
    assert_eq!(hist_text(&dir).unwrap().trim(), "version = 1");
    let before = history.generation();
    history.clear().unwrap();
    assert_eq!(history.generation(), before + 1, "clearing moves it on");
    let _ = std::fs::remove_dir_all(&dir);
}
```

### The tabs' messages

The tabs' messages are closed as the pane's others are: a tab by its
name; a filter only for History or Favorites, within the title's length
and with no control character; a history item by an address the history
records and its day; a favorite by one to three addresses in their
starred form; no field beside their own; a drop of a favorite numbered
as a lane's drop is. `clear-history` names nothing. A preview can't name one. This fails if a message
can carry a `javascript:` address, an unbounded or multi-line filter, or
a field it doesn't have.

```rust
#[test]
fn the_tabs_messages_are_closed() {
    let ok = |raw: &str| parse_pane(raw).unwrap_or_else(|| panic!("{raw}"));
    assert_eq!(ok(r#"{"type":"show-tab","tab":"history"}"#), PaneMessage::ShowTab { tab: Tab::History });
    assert_eq!(parse_pane_numbered(r#"{"type":"show-tab","tab":"open","seq":4}"#), Some((PaneMessage::ShowTab { tab: Tab::Open }, Some(4))));
    assert_eq!(ok(r#"{"type":"filter","tab":"favorites","text":"rust docs"}"#), PaneMessage::Filter { tab: Tab::Favorites, text: "rust docs".into() });
    assert_eq!(ok(r#"{"type":"more-history"}"#), PaneMessage::MoreHistory {});
    assert_eq!(ok(r#"{"type":"clear-history"}"#), PaneMessage::ClearHistory {});
    assert_eq!(parse_pane(r#"{"type":"clear-history","tab":"history"}"#), None, "clear-history names nothing");
    assert_eq!(ok(r#"{"type":"open-history","url":"file:///tmp/a.html"}"#), PaneMessage::OpenHistory { url: "file:///tmp/a.html".into() });
    assert_eq!(
        ok(r#"{"type":"remove-history","url":"https://a.example/#x","day":20417}"#),
        PaneMessage::RemoveHistory { url: "https://a.example/#x".into(), day: 20417 }
    );
    let urls = vec!["https://a.example/".to_string(), "https://b.example/".to_string()];
    assert_eq!(ok(r#"{"type":"open-favorite","urls":["https://a.example/","https://b.example/"]}"#), PaneMessage::OpenFavorite { urls: urls.clone() });
    assert_eq!(ok(r#"{"type":"remove-favorite","urls":["https://a.example/"]}"#), PaneMessage::RemoveFavorite { urls: urls[..1].to_vec() });
    assert_eq!(
        parse_pane_numbered(r#"{"type":"move-favorite","urls":["https://a.example/","https://b.example/"],"at":0,"seq":7}"#),
        Some((PaneMessage::MoveFavorite { urls: urls.clone(), section: None, at: 0 }, Some(7)))
    );
    assert_eq!(
        ok(r#"{"type":"add-lane","urls":["https://a.example/"],"titles":["A"],"at":0}"#),
        PaneMessage::AddLane { urls: urls[..1].to_vec(), titles: vec!["A".into()], section: None, at: 0 }
    );
    assert_eq!(
        parse_pane_numbered(r#"{"type":"add-lane","urls":["https://a.example/","https://b.example/"],"titles":["A","B"],"section":"e9","at":1,"seq":3}"#),
        Some((
            PaneMessage::AddLane { urls: urls.clone(), titles: vec!["A".into(), "B".into()], section: Some("e9".into()), at: 1 },
            Some(3),
        ))
    );
    assert_eq!(
        ok(r#"{"type":"add-lane","urls":["file:///tmp/a.html"],"titles":["Notes"],"at":2}"#),
        PaneMessage::AddLane { urls: vec!["file:///tmp/a.html".into()], titles: vec!["Notes".into()], section: None, at: 2 }
    );
    assert!(parse_pane(r#"{"type":"preview","drop":{"type":"add-lane","urls":["https://a.example/"],"titles":["A"],"at":0}}"#).is_some());
    let long = "x".repeat(MAX_TITLE_CHARS + 1);
    let long_url = format!("https://a.example/{}", "a".repeat(MAX_URL));
    for raw in [
        r#"{"type":"show-tab","tab":"settings"}"#.to_string(),
        r#"{"type":"show-tab"}"#.to_string(),
        r#"{"type":"show-tab","tab":"open","row":"e1"}"#.to_string(),
        r#"{"type":"filter","tab":"open","text":"x"}"#.to_string(),
        r#"{"type":"filter","tab":"history","text":"two\nlines"}"#.to_string(),
        format!(r#"{{"type":"filter","tab":"history","text":"{long}"}}"#),
        r#"{"type":"filter","tab":"history"}"#.to_string(),
        r#"{"type":"more-history","n":2}"#.to_string(),
        r#"{"type":"open-history","url":"javascript:alert(1)"}"#.to_string(),
        r#"{"type":"open-history","url":"about:blank"}"#.to_string(),
        format!(r#"{{"type":"open-history","url":"{long_url}"}}"#),
        r#"{"type":"remove-history","url":"https://a.example/"}"#.to_string(),
        r#"{"type":"remove-history","url":"https://a.example/","day":"today"}"#.to_string(),
        r#"{"type":"open-favorite","urls":[]}"#.to_string(),
        r#"{"type":"open-favorite","urls":["https://a.example/#f"]}"#.to_string(),
        r#"{"type":"open-favorite","urls":["data:text/html,x"]}"#.to_string(),
        r#"{"type":"open-favorite","urls":["a","b","c","d"]}"#.to_string(),
        r#"{"type":"open-favorite","urls":["https://a.example/","https://a.example/","https://a.example/","https://a.example/"]}"#.to_string(),
        r#"{"type":"open-favorite","url":"https://a.example/"}"#.to_string(),
        r#"{"type":"remove-favorite","urls":["javascript:alert(1)"]}"#.to_string(),
        r#"{"type":"move-favorite","urls":["https://a.example/"]}"#.to_string(),
        r#"{"type":"move-favorite","urls":["https://a.example/"],"at":-1}"#.to_string(),
        r#"{"type":"preview","drop":{"type":"move-favorite","urls":["https://a.example/"],"at":0}}"#.to_string(),
        r#"{"type":"add-lane","urls":["https://a.example/"],"titles":["A","B"],"at":0}"#.to_string(),
        r#"{"type":"add-lane","urls":["javascript:alert(1)"],"titles":[""],"at":0}"#.to_string(),
        r#"{"type":"add-lane","urls":["https://a.example/"],"at":0}"#.to_string(),
        r#"{"type":"add-lane","urls":["https://a.example/"],"titles":["A"],"at":0,"extra":1}"#.to_string(),
    ] {
        assert_eq!(parse_pane(&raw), None, "{raw}");
    }
    assert_eq!(parse(r#"{"type":"show-tab","tab":"history"}"#), None, "not the bar's");
    assert_eq!(parse_launcher(r#"{"type":"open-favorite","urls":["https://a.example/"]}"#), None, "not the launcher's");
}
```

### The History tab's list is kept

The list is worked out once and kept: with ten thousand visits, a
thousand states sent for the same visits (the same generation), the
same filter and page and the same day take the list kept, so a visit
added without moving the generation on doesn't show, which it would if
the list were worked out again. A new generation, a new filter, Show more and the next day each
work it out again. This fails if a state sent for a title or a
selection reads the whole history again, or if the list kept goes stale
when what it is made from changes.

```rust
#[test]
fn the_history_list_is_worked_out_only_when_what_it_is_made_from_changes() {
    let mut ui = sample_ui();
    let base = at("2026-11-25T08:00:00Z");
    let mut visits: Vec<Visit> =
        (0..10_000).map(|n| Visit { url: format!("https://site{n}.example/"), title: None, at: base + n as u64 }).collect();
    visits.push(Visit { url: "https://p2.example/".into(), title: Some("P2".into()), at: base + 10_000 });
    let utc = |_: u64| 0;
    let now = base + 20_000;
    let first = ui.history_pane(&visits, 1, now, &utc);
    assert_eq!((first.total, first.days[0].items[0].url.as_str()), (10_001, "https://p2.example/"));
    visits.push(Visit { url: "https://new.example/".into(), title: None, at: now });
    for _ in 0..1_000 {
        assert_eq!(ui.history_pane(&visits, 1, now, &utc), first, "the list kept, not worked out again");
    }
    let next = ui.history_pane(&visits, 2, now, &utc);
    assert_eq!((next.total, next.days[0].items[0].url.as_str()), (10_002, "https://new.example/"), "a new generation");
    assert!(ui.set_filter(Tab::History, "site9999"));
    let filtered = ui.history_pane(&visits, 2, now, &utc);
    assert_eq!(filtered.days.iter().map(|d| d.items.len()).sum::<usize>(), 1, "a new filter");
    assert!(ui.set_filter(Tab::History, ""));
    ui.more_history();
    assert_eq!(ui.history_pane(&visits, 2, now, &utc).days.iter().map(|d| d.items.len()).sum::<usize>(), 2 * HISTORY_PAGE, "Show more");
    assert_eq!(ui.history_pane(&visits, 2, now + 86_400, &utc).days[0].label, "Yesterday", "the next day");
}
```

### The tabs' items act only on their lists

`tab_asked` opens a history item only for an address the history holds,
and a favorite, or removes or moves one, only where the list holds it;
a favorite is moved only while the Favorites tab isn't filtered. A
filter of only spaces is no filter, so the favorite moves and the list
is the whole list; `" x "` still filters, so the move is refused. Each
of these is checked with an item the list does hold first, so the
refusals are the checks', not a message that does nothing anyway. This
fails if a message can open an address the user never visited or
starred, or move a favorite to a place counted in a filtered list, or
if spaces alone are taken for a filter.

```rust
#[test]
fn the_tabs_items_act_only_on_what_their_lists_hold() {
    let mut ui = sample_ui();
    let visits = [Visit { url: "https://seen.example/".into(), title: None, at: 1_795_428_930 }];
    let urls = |list: &[&str]| -> Vec<String> { list.iter().map(|u| u.to_string()).collect() };
    let open_h = |url: &str| PaneMessage::OpenHistory { url: url.into() };
    assert_eq!(ui.tab_asked(&open_h("https://seen.example/"), &visits), TabAsked::Open(urls(&["https://seen.example/"])), "control");
    assert_eq!(ui.tab_asked(&open_h("https://never.example/"), &visits), TabAsked::Nothing, "never visited");
    assert_eq!(ui.tab_asked(&open_h("https://seen.example/"), &[]), TabAsked::Nothing, "the history cleared");

    ui.favorites.add("https://a.example/", "A");
    ui.favorites.add("https://b.example/", "B");
    let lane = [("https://c.example/".to_string(), "C".to_string()), ("https://d.example/".to_string(), "D".to_string())];
    assert_eq!(ui.favorites.toggle_lane(&lane), Some(true));
    let lane = urls(&["https://c.example/", "https://d.example/"]);
    let open_f = |u: &[String]| PaneMessage::OpenFavorite { urls: u.to_vec() };
    assert_eq!(ui.tab_asked(&open_f(&lane), &[]), TabAsked::Open(lane.clone()), "control");
    assert_eq!(ui.tab_asked(&open_f(&lane[..1]), &[]), TabAsked::Nothing, "a page of a lane isn't a favorite");
    assert_eq!(ui.tab_asked(&open_f(&urls(&["https://x.example/"])), &[]), TabAsked::Nothing, "never starred");
    let remove = |u: &[String]| PaneMessage::RemoveFavorite { urls: u.to_vec() };
    assert_eq!(ui.tab_asked(&remove(&urls(&["https://x.example/"])), &[]), TabAsked::Nothing);
    assert_eq!(ui.favorites.entries().len(), 3, "nothing removed");

    let move_to = |u: &[String], at| PaneMessage::MoveFavorite { urls: u.to_vec(), section: None, at };
    assert!(ui.set_filter(Tab::Favorites, "c"));
    assert_eq!(ui.tab_asked(&move_to(&lane, 0), &[]), TabAsked::Nothing, "filtered: refused");
    assert_eq!(ui.favorites.entries()[2].len(), 2, "the lane where it was");
    assert!(ui.set_filter(Tab::Favorites, ""));
    assert_eq!(ui.favorites_pane().items.len(), 3, "empty: every favorite");
    assert_eq!(ui.tab_asked(&move_to(&lane, 0), &[]), TabAsked::Changed, "unfiltered: moved");
    assert_eq!(ui.favorites.entries()[0].len(), 2);
    assert!(ui.favorites.add("https://n.test/", "N"));
    assert!(ui.set_filter(Tab::Favorites, "   "));
    assert_eq!(ui.favorites_pane().filter, "   ");
    assert_eq!(ui.favorites_pane().items.len(), 4, "spaces only: every favorite");
    assert_eq!(ui.tab_asked(&move_to(&lane, 2), &[]), TabAsked::Changed, "spaces only: moved");
    assert_eq!(ui.favorites.entries()[2].len(), 2);
    assert!(ui.set_filter(Tab::Favorites, " x "));
    let listed = ui.favorites_pane();
    assert_eq!(listed.filter, " x ");
    assert_eq!(listed.items.len(), 3, "a word still filters");
    assert!(listed.items.iter().all(|i| i.urls.iter().any(|u| u.contains('x'))));
    assert_eq!(ui.tab_asked(&move_to(&lane, 0), &[]), TabAsked::Nothing, "filtered: refused");
    assert_eq!(ui.favorites.entries()[2].len(), 2, "left where it was");
    assert!(ui.set_filter(Tab::Favorites, ""));
    let utc = |_: u64| 0;
    let shown = |ui: &Ui| ui.history_pane(&visits, 1, visits[0].at, &utc).days.iter().map(|d| d.items.len()).sum::<usize>();
    assert_eq!(shown(&ui), 1, "empty: the visit");
    assert!(ui.set_filter(Tab::History, "   "));
    assert_eq!(shown(&ui), 1, "spaces only: the visit");
    assert!(ui.set_filter(Tab::History, " x "));
    assert_eq!(shown(&ui), 1, "the word is in the address, so it stays");
    assert!(ui.set_filter(Tab::History, "qq"));
    assert_eq!(shown(&ui), 0, "a word still filters the history");
    assert!(ui.set_filter(Tab::History, ""));
    assert_eq!(shown(&ui), 1, "empty again: the visit");
    assert_eq!(ui.tab_asked(&move_to(&urls(&["https://x.example/"]), 0), &[]), TabAsked::Nothing, "not in the list");
    assert_eq!(ui.tab_asked(&remove(&lane), &[]), TabAsked::Changed, "control");
    assert_eq!(ui.tab_asked(&remove(&lane), &[]), TabAsked::Nothing, "gone");
    assert_eq!(ui.tab_asked(&PaneMessage::MoreHistory {}, &visits), TabAsked::Nothing);
}
```

## A Markdown page's mode (W5)

`md` is a Markdown page; `modes` is main's `Modes` for the tests.

```rust
fn md(id: &str, url: &str) -> Page {
    Page { id: id.into(), title: String::new(), url: url.into(), kind: Kind::Page, zoom: None }
}

fn modes(set: &[(&str, &str, Mode)]) -> Modes {
    set.iter().map(|&(id, url, mode)| (id.to_string(), (url.to_string(), mode))).collect()
}
```

A split is its two halves side by side, the editor first, at one
address. Closing either half leaves the other as itself, alone: the
editor in Edit, the preview in Preview (the Human, 2026-12-05). A half
moved away is alone the same way, and so are halves out of order or at
other addresses. A whole split is left as it is, and a page at an address
other than its mode's has none. This fails if a broken pair keeps a
split's mode, or a whole one loses it.

```rust
#[test]
fn a_split_half_alone_is_itself() {
    let a = "file:///n/a.md";
    let whole = Navigator::from_items(vec![loose(row_with("e1", vec![md("e2", a), md("e3", a)]))]);
    let split = modes(&[("e2", a, Mode::SplitEdit), ("e3", a, Mode::SplitPreview)]);
    let mut kept = split.clone();
    whole.unsplit(&mut kept);
    assert_eq!(kept, split, "a whole split is kept");

    let editor_alone = Navigator::from_items(vec![loose(row_with("e1", vec![md("e2", a)]))]);
    let mut m = split.clone();
    editor_alone.unsplit(&mut m);
    assert_eq!(m, modes(&[("e2", a, Mode::Edit)]), "the preview closed: the editor, in Edit");

    let preview_alone = Navigator::from_items(vec![loose(row_with("e1", vec![md("e3", a)]))]);
    let mut m = split.clone();
    preview_alone.unsplit(&mut m);
    assert!(m.is_empty(), "the editor closed: the preview, in Preview");

    let apart = Navigator::from_items(vec![loose(row_with("e1", vec![md("e2", a)])), loose(row_with("e4", vec![md("e3", a)]))]);
    let mut m = split.clone();
    apart.unsplit(&mut m);
    assert_eq!(m, modes(&[("e2", a, Mode::Edit)]), "moved apart: each alone");

    let swapped = Navigator::from_items(vec![loose(row_with("e1", vec![md("e3", a), md("e2", a)]))]);
    let mut m = split.clone();
    swapped.unsplit(&mut m);
    assert_eq!(m, modes(&[("e2", a, Mode::Edit)]), "the preview first is no split");

    let between = Navigator::from_items(vec![loose(row_with("e1", vec![md("e2", a), md("e5", "file:///n/b.md"), md("e3", a)]))]);
    let mut m = split.clone();
    between.unsplit(&mut m);
    assert_eq!(m, modes(&[("e2", a, Mode::Edit)]), "a page between them breaks the pair");

    let mut gone = modes(&[("e2", "file:///n/b.md", Mode::Edit)]);
    whole.unsplit(&mut gone);
    assert!(gone.is_empty(), "a mode at another address is forgotten");
}
```

`split_beside` adds the preview right after the editor, at its address
and with its title, with the editor still focused, and only while the
lane has room. This fails if the new page goes elsewhere, or a lane of
three gains a fourth.

```rust
#[test]
fn a_split_adds_its_preview_beside_the_editor_while_the_lane_has_room() {
    let a = "file:///n/a.md";
    let mut editor = md("e2", a);
    editor.title = "a.md".into();
    let mut n = Navigator::from_items(vec![loose(row_with("e1", vec![md("e4", "https://x.test/"), editor, md("e5", "https://y.test/")]))]);
    assert!(!n.lane_has_room("e2"));
    assert_eq!(n.split_beside("e2"), None, "a lane of three");
    n.close("e5");
    n.select_page("e1", "e2");
    assert!(n.lane_has_room("e2"));
    let new = n.split_beside("e2").expect("room for the preview");
    let row = &n.rows()[0];
    assert_eq!(row.pages.iter().map(|p| p.id.as_str()).collect::<Vec<_>>(), ["e4", "e2", new.as_str()]);
    assert_eq!((row.pages[2].url.as_str(), row.pages[2].title.as_str(), row.pages[2].kind), (a, "a.md", Kind::Page));
    assert_eq!(n.focused_page().map(|p| p.id.as_str()), Some("e2"), "the editor stays focused");
}
```

The file keeps a split over a restart (E5): each Markdown page's mode is
written beside it, but Preview, which is no mode, and read back, so the
pair is a split again. A mode on a page that isn't a Markdown page isn't
written. This fails if a mode is lost, written where it means nothing, or
read back as another.

```rust
#[test]
fn modes_are_written_beside_their_pages_and_read_back() {
    let a = "file:///n/a.md";
    let n = Navigator::from_items(vec![
        loose(row_with("e1", vec![md("e2", a), md("e3", a)])),
        loose(row_with("e4", vec![md("e5", "file:///n/b.md"), md("e6", "https://x.test/")])),
    ]);
    let set = modes(&[
        ("e2", a, Mode::SplitEdit),
        ("e3", a, Mode::SplitPreview),
        ("e5", "file:///n/b.md", Mode::Edit),
        ("e6", "https://x.test/", Mode::Edit),
    ]);
    let text = n.to_toml_saved(&Marks::new(), &set);
    assert!(text.starts_with("version = 7\n"), "{text}");
    assert_eq!(text.matches("mode = ").count(), 3, "the web page's mode isn't written\n{text}");
    assert!(text.contains("url = \"file:///n/a.md\"\nkind = \"page\"\nmode = \"split-edit\"\n"), "{text}");
    assert!(text.contains("mode = \"split-preview\"\n") && text.contains("mode = \"edit\"\n"), "{text}");
    let (again, _, read) = Navigator::read_toml_saved(&text).unwrap_or_else(|d| panic!("{d:?}\n{text}"));
    let mut want = set.clone();
    want.remove("e6");
    assert_eq!(read, want);
    assert_eq!(again.to_toml_saved(&Marks::new(), &read), text);
}
```

A new document (W5) is left out of the file, with its mode: its page,
and a row or a split it leaves with no page, so the lane isn't
restored, while the rest of the row, and a section it leaves empty, are
written and read back. No file holds a `mako-new` address. This fails if
a new document's address reaches the file, or an emptied row is written.

```rust
#[test]
fn new_documents_are_left_out_of_the_file() {
    let a = "file:///n/a.md";
    let n = Navigator::from_items(vec![
        loose(row_with("e10", vec![md("e1", a), md("e2", "mako-new:1")])),
        loose(row_with("e11", vec![md("e3", "mako-new:2"), md("e4", "mako-new:2")])),
        loose(row_with("e14", vec![md("e15", "mako-source:1")])),
        section("e12", "Notes", vec![row_with("e13", vec![md("e5", "mako-new:3")])]),
    ]);
    let set = modes(&[("e2", "mako-new:1", Mode::Edit), ("e3", "mako-new:2", Mode::SplitEdit), ("e4", "mako-new:2", Mode::SplitPreview)]);
    let text = n.to_toml_saved(&Marks::new(), &set);
    assert!(!text.contains("mako-new") && !text.contains("mako-source") && !text.contains("mode = "), "{text}");
    let (again, _, read) = Navigator::read_toml_saved(&text).unwrap_or_else(|d| panic!("{d:?}\n{text}"));
    assert!(read.is_empty());
    let rows: Vec<(String, Vec<String>)> =
        again.rows().iter().map(|r| (r.id.clone(), r.pages.iter().map(|p| p.id.clone()).collect())).collect();
    assert_eq!(rows, [("e10".to_string(), vec!["e1".to_string()])]);
    assert!(matches!(&again.items()[1], Item::Section(s) if s.id == "e12" && s.rows.is_empty()), "the section stays, empty");
}
```

A new document's pill reads "Markdown" under its title, and has no
tooltip while it isn't running: its address is never shown. This fails
if the address shows on hover, or the line says "Empty".

```rust
#[test]
fn a_new_documents_pill_shows_no_address() {
    let n = Navigator::from_items(vec![loose(row_with("r1", vec![md("e1", "mako-new:1")]))]);
    let mut ui = Ui::new(n, String::new());
    assert!(ui.rows.set_title("e1", "Untitled"));
    let pill = ui.pane(|_| false).rows[0].pages[0].clone();
    assert_eq!((pill.title.as_str(), pill.detail.as_str(), pill.tooltip.as_str()), ("Untitled", "Markdown", ""));
    assert!(!pill.can_add_favorite, "a new document can't be a favorite");
}
```

A version-6 file has no modes: one written by hand in it is dropped, and
it reads with every Markdown page a preview, as before W5, and is saved
as version 7. A mode that isn't one of the four is no mode (a preview),
and the file still reads; a split's other half, then alone, is itself.
This fails if an older file's mode is honoured, or a bad one damages the
file.

```rust
#[test]
fn an_older_or_bad_mode_is_a_preview() {
    let page = |id: &str, mode: &str| format!("\n[[item.page]]\nid = \"{id}\"\ntitle = \"\"\nurl = \"file:///n/a.md\"\nkind = \"page\"\n{mode}");
    let file = |version: u32, first: &str, second: &str| format!("version = {version}\n{}{}{}", item_toml("e1"), page("e2", first), page("e3", second));
    let split = ("mode = \"split-edit\"\n", "mode = \"split-preview\"\n");
    let (_, _, read) = Navigator::read_toml_saved(&file(6, split.0, split.1)).unwrap();
    assert!(read.is_empty(), "version 6 has no modes");
    let (n, _, read) = Navigator::read_toml_saved(&file(7, split.0, split.1)).unwrap();
    assert_eq!(read.len(), 2, "control: version 7 reads them");
    assert!(n.to_toml_saved(&Marks::new(), &Modes::new()).starts_with("version = 7\n"));
    for bad in ["mode = \"split\"\n", "mode = 1\n", "mode = \"Edit\"\n", "mode = [\"edit\"]\n"] {
        let (n, _, read) = Navigator::read_toml_saved(&file(7, bad, split.1)).unwrap_or_else(|d| panic!("{bad}: {d:?}"));
        assert!(read.is_empty(), "{bad}: no mode, and the preview alone is itself");
        assert_eq!(n.rows()[0].pages.len(), 2, "{bad}: the rest reads");
    }
}
```

A version-7 file holds W6's link marks and W5's modes together: a file
link on an HTML lane, a Markdown page's link on a table's lane, and a
Markdown page in Edit, each read back as written, and written again as
version 7 with all three. A version-6 file, as W6's builds wrote it,
keeps its marks, the `file` mark among them. This fails if the merged
format drops either change, or a W6 file loses its marks.

```rust
#[test]
fn version_7_holds_link_marks_and_modes() {
    let page = |id: &str, url: &str, extra: &str| format!("\n[[item.page]]\nid = \"{id}\"\ntitle = \"\"\nurl = \"{url}\"\nkind = \"page\"\n{extra}");
    let body = |version: u32, mode: &str| {
        format!(
            "version = {version}\n{}{}{}{}",
            item_toml("e1"),
            page("e2", "file:///s/z.html", "link = \"file\"\n"),
            page("e3", "file:///s/t.csv", "link = \"page\"\n"),
            page("e4", "file:///s/n.md", mode),
        )
    };
    let want = marks(&[("e2", "file:///s/z.html", LinkFrom::File), ("e3", "file:///s/t.csv", LinkFrom::Page)]);
    let (n, read, modes) = Navigator::read_toml_saved(&body(7, "mode = \"edit\"\n")).unwrap_or_else(|d| panic!("{d:?}"));
    assert_eq!(read, want);
    assert_eq!(modes.get("e4").map(|(u, m)| (u.as_str(), *m)), Some(("file:///s/n.md", Mode::Edit)));
    let text = n.to_toml_saved(&read, &modes);
    assert!(text.starts_with("version = 7\n"), "{text}");
    assert!(text.contains("link = \"file\"\n") && text.contains("link = \"page\"\n") && text.contains("mode = \"edit\"\n"), "{text}");
    let (_, again, modes_again) = Navigator::read_toml_saved(&text).unwrap_or_else(|d| panic!("{d:?}\n{text}"));
    assert_eq!((again, modes_again), (read, modes));
    let (_, six, none) = Navigator::read_toml_saved(&body(6, "")).unwrap_or_else(|d| panic!("{d:?}"));
    assert_eq!(six, want, "a W6 version-6 file keeps its marks");
    assert!(none.is_empty());
}
```

A Markdown page's two views share its place by its mode: in Edit and in
a split's editor the editor fills it; in Preview the bar is the top 40 px
and the preview the rest, together the whole place; a split's preview
fills it alone. A place shorter than the bar is all bar. This fails if
the two overlap or leave a gap, or a split's preview gets a bar.

```rust
#[test]
fn a_markdown_pages_views_share_its_place_by_mode() {
    let place = Rect { x: 300, y: 44, width: 600, height: 700 };
    assert_eq!(markdown_places(place, Mode::Edit), (Some(place), None));
    assert_eq!(markdown_places(place, Mode::SplitEdit), (Some(place), None));
    assert_eq!(markdown_places(place, Mode::SplitPreview), (None, Some(place)));
    let (bar, preview) = markdown_places(place, Mode::Preview);
    assert_eq!(bar, Some(Rect { height: MARKDOWN_BAR_HEIGHT, ..place }));
    assert_eq!(preview, Some(Rect { y: 44 + MARKDOWN_BAR_HEIGHT, height: 700 - MARKDOWN_BAR_HEIGHT, ..place }));
    let short = Rect { height: 10, ..place };
    assert_eq!(markdown_places(short, Mode::Preview), (Some(short), Some(Rect { y: 54, height: 0, ..short })));
}
```

A web page's link to a file asks with a notice (the Human's ruling
of 2026-12-08) that names the site and the file, offers Open and
Dismiss, can't be acknowledged away unanswered, and holds only while
its question is the asking page's current one. Fails if it could be
cleared by Acknowledge all, or outlives its question.

```rust
#[test]
fn a_file_link_question_is_a_notice_with_open_and_dismiss_while_it_is_current() {
    let kind = NoticeKind::FileLinkAsk {
        page: "e1".into(),
        seq: 4,
        site: "https://x.test".into(),
        shown: "file:///tmp/a.html".into(),
    };
    assert_eq!(kind.actions(), &[NoticeAction::OpenLink, NoticeAction::Dismiss]);
    assert_eq!(kind.label(NoticeAction::OpenLink), "Open");
    assert!(!kind.acknowledge_only());
    assert_eq!(kind.detail(), "https://x.test links to file:///tmp/a.html. Open it?");
    let now = |asks: Vec<(String, u64)>| NoticeConditions { asks, ..Default::default() };
    assert!(kind.relevant(&now(vec![("e1".into(), 4)])));
    assert!(!kind.relevant(&now(vec![("e1".into(), 5)])), "a newer question replaced it");
    assert!(!kind.relevant(&now(vec![])), "answered, or its page gone");
    let mut notices = Notices::default();
    let id = notices.add(kind, "12:00".into()).unwrap();
    assert_eq!(notices.acknowledge_all(), 0);
    assert!(!notices.acknowledge(id));
    assert_eq!(notices.act(id, NoticeAction::Dismiss), Some(NoticeAction::Dismiss));
}
```

## The saved queries (W7 task 6)

A query run again isn't added twice: it moves to the end, the most
recent, keeping its name; a new one is named by its text. `remove` says
where a query was, and `restore` puts it back there, unless its text is
in the list again. This fails if a text is kept twice, or the order
isn't recency.

```rust
#[test]
fn saved_queries_are_kept_once_in_order_of_use() {
    let mut q = Queries::default();
    for text in ["a = 1", "b = 2", "c = 3", "a = 1"] {
        q.used(text);
    }
    let texts = |q: &Queries| q.list().iter().map(|x| x.text.clone()).collect::<Vec<_>>();
    assert_eq!(texts(&q), ["b = 2", "c = 3", "a = 1"]);
    assert!(q.list().iter().all(|x| x.name == x.text));
    let (at, removed) = q.remove("c = 3").expect("there");
    assert_eq!((at, texts(&q)), (1, vec!["b = 2".to_string(), "a = 1".to_string()]));
    assert!(q.remove("c = 3").is_none(), "not there twice");
    assert!(q.restore(at, removed.clone()));
    assert_eq!(texts(&q), ["b = 2", "c = 3", "a = 1"], "back where it was");
    let (at, removed) = q.remove("c = 3").unwrap();
    q.used("c = 3");
    assert!(!q.restore(at, removed), "run again since: not put back twice");
    assert_eq!(texts(&q), ["b = 2", "a = 1", "c = 3"]);
    let (_, last) = q.remove("c = 3").unwrap();
    q.remove("b = 2");
    assert!(q.restore(9, last), "a place past the end is the end");
    assert_eq!(texts(&q), ["a = 1", "c = 3"]);
}
```

`queries.toml` is version 1, one `[[query]]` per query, oldest first,
read back the same; an empty list is the version alone. Another version,
an unknown key, a blank text or a text twice is damaged. No file is no
queries and reading writes nothing; a change is written, an unchanged
list isn't, and no temporary file is left. A damaged file is set aside
as the favorites' is, kept whole, the list empty, with a notice; a
folder in its place is set aside too.

```rust
#[test]
fn the_queries_file_is_written_read_and_set_aside_when_damaged() {
    let mut q = Queries::default();
    assert_eq!(q.to_toml(), "version = 1\n");
    q.used("city = 'Oslo'");
    q.used("n > \"5\"");
    let text = q.to_toml();
    assert!(text.starts_with("version = 1\n") && text.find("Oslo").unwrap() < text.find("n > ").unwrap(), "{text}");
    assert_eq!(Queries::from_toml(&text), Ok(q.clone()));
    for bad in [
        "version = 2\n",
        "version = 1\n[[query]]\nname = \"a\"\ntext = \"a = 1\"\nstar = true\n",
        "version = 1\n[[query]]\nname = \"a\"\ntext = \" \"\n",
        "version = 1\n[[query]]\nname = \"a\"\ntext = \"a = 1\"\n[[query]]\nname = \"b\"\ntext = \"a = 1\"\n",
        "version = 1\n[[query]]\ntext = \"a = 1\"\n",
        "not toml",
    ] {
        assert!(Queries::from_toml(bad).is_err(), "{bad}");
    }

    let dir = favorites_folder("queries");
    let (mut file, read, aside) = QueriesFile::read(&dir);
    assert!(aside.is_none() && read.list().is_empty());
    assert!(!dir.join("queries.toml").exists(), "reading writes nothing");
    assert!(matches!(file.save(&q), Saved::Written));
    assert!(matches!(file.save(&q), Saved::Unchanged));
    let (_, again, aside) = QueriesFile::read(&dir);
    assert!(aside.is_none());
    assert_eq!(again, q);
    let left: Vec<_> = std::fs::read_dir(&dir).unwrap().flatten().map(|e| e.file_name()).collect();
    assert_eq!(left, ["queries.toml"], "no temporary file is left");
    let _ = std::fs::remove_dir_all(&dir);

    let dir = favorites_folder("queries-damaged");
    let damaged = "version = 7\n";
    std::fs::write(dir.join("queries.toml"), damaged).unwrap();
    let (mut file, read, aside) = QueriesFile::read(&dir);
    let aside = aside.expect("set aside");
    assert!(aside.saving && read.list().is_empty());
    assert!(aside.notice.contains("saved queries couldn't be read") && aside.notice.contains("queries.toml.damaged-"), "{}", aside.notice);
    assert_eq!(std::fs::read_to_string(&aside.kept).unwrap(), damaged, "kept whole");
    assert!(matches!(file.save(&q), Saved::Written));
    assert_eq!(std::fs::read_to_string(&aside.kept).unwrap(), damaged, "never written over");
    let _ = std::fs::remove_dir_all(&dir);

    let dir = favorites_folder("queries-folder");
    std::fs::create_dir(dir.join("queries.toml")).unwrap();
    let (_, read, aside) = QueriesFile::read(&dir);
    assert!(aside.expect("a folder in its place is set aside too").kept.is_dir() && read.list().is_empty());
    let _ = std::fs::remove_dir_all(&dir);
}
```

A damaged `queries.toml`'s reason names a line or a query's place,
never a query's text, so the pane's notice can't carry one.

```rust
#[test]
fn a_damaged_queries_files_reason_quotes_no_query() {
    for (bad, why) in [
        ("version = 1\n[[query]]\nname = \"secret\"\ntext = \"secret\"\n[[query]]\nname = \"secret\"\ntext = \"secret\"\n", "query 2 is in the list twice"),
        ("version = 1\n[[query]]\nname = \"secret\"\ntext = \"secret\"\nsecret = true\n", "at line 5"),
        ("version = 1\n\n[[query]]\nname = \"secret\ntext = \"secret\"\n", "at line 4"),
    ] {
        let reason = Queries::from_toml(bad).unwrap_err().0;
        assert!(reason.contains(why) && !reason.contains("secret"), "{reason}");
    }
    let dir = favorites_folder("queries-quiet");
    std::fs::write(dir.join("queries.toml"), "version = 1\n[[query]]\nname = \"secret\"\ntext = \"secret\"\nsecret = 1\n").unwrap();
    let (_, _, aside) = QueriesFile::read(&dir);
    let notice = aside.expect("set aside").notice;
    assert!(!notice.contains("secret"), "{notice}");
    let _ = std::fs::remove_dir_all(&dir);
}
```
