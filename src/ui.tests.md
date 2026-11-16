# UI: tests

The tests of the UI part (`ui.md`), in the order of its sections: the
navigator, the address field, the layout, the messages, the state sent to
the views, the UI's state, the user's navigation, the file, and trust
(written before its code, M4 T9). They are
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
one or a few tests per rule: rows of one or two pages, the selection, the
focus, New, a typed URL, moving, pairing, unpairing and closing, ids, and
unknown ids. A test then applies a few thousand random operations and
checks the model's invariants after each. The last group checks the titles
and URLs pages report.

### Fixtures

`page` makes a page whose title is its id; a web page gets a URL, a terminal
none.

```rust
fn page(id: &str, kind: Kind) -> Page {
    let url = match kind {
        Kind::Page => format!("https://{id}.example/"),
        Kind::Terminal => String::new(),
    };
    Page { id: id.to_string(), title: id.to_string(), url, kind }
}
```

`row` makes a row.

```rust
fn row(id: &str, folder: &str, left: Page, right: Option<Page>) -> Row {
    Row { id: id.to_string(), folder: folder.to_string(), left, right }
}
```

Most tests start from the same four rows:

| Row  | Folder  | Left           | Right    |
|------|---------|----------------|----------|
| `r1` |         | `p1`, terminal |          |
| `r2` | `Local` | `e1`, page     | `e2`, page |
| `r3` | `Local` | `e3`, page     |          |
| `r4` |         | `p2`, page     |          |

So there is a pair, single rows at the top level and in a folder, and a
terminal. The ids mix the forms a counter might produce (`e1`, `p1`, `r1`),
so a new id that merely continues a counter would collide with one of them.

```rust
fn sample_rows() -> Vec<Row> {
    vec![
        row("r1", "", page("p1", Kind::Terminal), None),
        row("r2", "Local", page("e1", Kind::Page), Some(page("e2", Kind::Page))),
        row("r3", "Local", page("e3", Kind::Page), None),
        row("r4", "", page("p2", Kind::Page), None),
    ]
}
```

`sample` is a navigator holding those rows, made as the file makes one.

```rust
fn sample() -> Navigator {
    Navigator::from_rows(sample_rows())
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
    let mut v = vec![r.left.id.clone()];
    if let Some(p) = &r.right {
        v.push(p.id.clone());
    }
    v
}
```

```rust
fn get<'a>(n: &'a Navigator, id: &str) -> &'a Row {
    n.rows().iter().find(|r| r.id == id).unwrap_or_else(|| panic!("no row {id}"))
}
```

```rust
fn focused(n: &Navigator) -> Option<String> {
    n.focused_page().map(|p| p.id.clone())
}
```

`focus` gives the side that has the focus, or Left with nothing selected.
The navigator doesn't show the side, only the focused page, and in a single
row the page is the same on either side; the tests read the side through the
private `focus_at` so that they can check a single row never keeps Right.

```rust
fn focus(n: &Navigator) -> Side {
    n.focus_at().map_or(Side::Left, |(_, side)| side)
}
```

A snapshot of everything observable, for checking that an operation changed
nothing. The focus side is included only when a row is selected, since it
means nothing otherwise.

```rust
#[derive(Debug, PartialEq, Eq)]
struct Snapshot {
    rows: Vec<Row>,
    selected: Option<String>,
    focus: Option<Side>,
    focused: Option<String>,
}
```

`snap` takes it.

```rust
fn snap(n: &Navigator) -> Snapshot {
    let selected = n.selected().map(str::to_string);
    let focus = selected.as_ref().map(|_| focus(n));
    Snapshot { rows: n.rows().to_vec(), selected, focus, focused: focused(n) }
}
```

### A row holds one or two pages, never more

A row's type holds a left page and an optional right one, so it can't hold
three or none. What is left to test is that no operation tries: pairing into
a two-page row, on either side, is refused and changes nothing, with page and
row in the same folder so that the full row is the only reason. As a
positive control, pairing into a single row succeeds, and pairing into it
again once it is a pair is refused. This fails if `pair` stops checking that
the target row has a free side, which would overwrite a page.

```rust
#[test]
fn a_row_never_holds_three_pages() {
    let mut n = sample();
    let before = snap(&n);
    assert!(!n.pair("e3", "r2", Side::Left));
    assert!(!n.pair("e3", "r2", Side::Right));
    assert_eq!(snap(&n), before);

    assert!(n.pair("e2", "r3", Side::Right));
    assert_eq!(page_ids(get(&n, "r3")), ["e3", "e2"]);
    let before = snap(&n);
    for side in [Side::Left, Side::Right] {
        assert!(!n.pair("e1", "r3", side));
    }
    assert_eq!(snap(&n), before);
}
```

### At most one row is selected

A new navigator and a loaded one have nothing selected (D54), and a loaded
one keeps its rows as given. With nothing selected, `focus` is Left.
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
    assert_eq!(focus(&n), Side::Left);
    assert!(n.focused_page().is_none());

    let mut n = sample();
    assert_eq!(n.rows(), sample_rows().as_slice());
    assert_eq!(n.selected(), None);
    assert_eq!(focus(&n), Side::Left);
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

`shown` is the selected row's pages, left first: nothing with nothing
selected, one page for a single row, two for a pair. This fails if `shown`
gives anything else.

```rust
#[test]
fn shown_is_the_selected_rows_pages() {
    let mut n = sample();
    assert!(n.shown().is_empty());
    n.select("r3");
    assert_eq!(n.shown(), ["e3"]);
    n.select("r2");
    assert_eq!(n.shown(), ["e1", "e2"]);
}
```

### The focus

A single-page row counts as both sides: whichever half is clicked, its only
page is focused, and `focus` stays Left. No hidden side is kept for a
single row, so nothing remembered there can decide the focus later. This
fails if `click` keeps Right on a single row.

```rust
#[test]
fn a_single_row_counts_as_both_sides() {
    let mut n = sample();
    assert!(n.select("r1"));
    assert_eq!(focused(&n).as_deref(), Some("p1"));
    n.click(Side::Right);
    assert_eq!(focus(&n), Side::Left);
    assert_eq!(focused(&n).as_deref(), Some("p1"));
    n.click(Side::Left);
    assert_eq!(focus(&n), Side::Left);
    assert_eq!(focused(&n).as_deref(), Some("p1"));
}
```

When one half of the selected pair closes, the row left is a single row, so
the focus is Left, whichever half was clicked and whichever half closed.
This fails if closing leaves the focus on Right in a row that is no longer a
pair.

```rust
#[test]
fn closing_half_of_the_selected_pair_leaves_the_focus_left() {
    for (closing, staying) in [("e1", "e2"), ("e2", "e1")] {
        for clicked in [Side::Left, Side::Right] {
            let mut n = sample();
            assert!(n.select("r2"));
            n.click(clicked);
            assert!(n.close(closing));
            assert_eq!(focus(&n), Side::Left, "{closing} closed, {clicked:?} clicked");
            assert_eq!(focused(&n).as_deref(), Some(staying), "{closing} closed, {clicked:?} clicked");
        }
    }
}
```

Pairing a page into the selected row, a single row, focuses the dropped
page, on whichever side it lands. A click on the single row beforehand makes
no difference: the click on Right before a drop on Left, and the click on
Left before a drop on Right, are the cases a remembered side would get
wrong. This fails if pairing keeps the old focus instead of moving it to the
dropped page.

```rust
#[test]
fn pairing_into_the_selected_row_focuses_the_dropped_page() {
    for side in [Side::Left, Side::Right] {
        for clicked in [Side::Left, Side::Right] {
            let mut n = sample();
            assert!(n.select("r1"));
            n.click(clicked);
            assert!(n.pair("p2", "r1", side));
            assert_eq!(n.selected(), Some("r1"), "dropped {side:?}, {clicked:?} clicked");
            assert_eq!(focus(&n), side, "dropped {side:?}, {clicked:?} clicked");
            assert_eq!(focused(&n).as_deref(), Some("p2"), "dropped {side:?}, {clicked:?} clicked");
        }
    }
}
```

In a pair, a click moves the focus to the half clicked, and back. This
fails if `click` stops moving the focus in a pair.

```rust
#[test]
fn a_click_moves_the_focus() {
    let mut n = sample();
    assert!(n.select("r2"));
    assert_eq!(focus(&n), Side::Left);
    assert_eq!(focused(&n).as_deref(), Some("e1"));
    n.click(Side::Right);
    assert_eq!(focus(&n), Side::Right);
    assert_eq!(focused(&n).as_deref(), Some("e2"));
    n.click(Side::Left);
    assert_eq!(focus(&n), Side::Left);
    assert_eq!(focused(&n).as_deref(), Some("e1"));
}
```

Selecting another row puts the focus on its left, including when coming back
to a pair whose right half had the focus. The control is that the focus was
on the right before. This fails if a row remembers its focus across a change
of selection.

```rust
#[test]
fn selecting_another_row_focuses_its_left() {
    let mut n = sample();
    assert!(n.select("r2"));
    n.click(Side::Right);
    assert_eq!(focus(&n), Side::Right);
    assert!(n.select("r4"));
    assert_eq!(focus(&n), Side::Left);
    assert_eq!(focused(&n).as_deref(), Some("p2"));
    assert!(n.select("r2"));
    assert_eq!(focus(&n), Side::Left);
    assert_eq!(focused(&n).as_deref(), Some("e1"));
}
```

### New

New makes a launcher (D118) in a new single row at the end, at the top level
(folder `""`), selects that row and focuses its page, and leaves the other
rows alone. The launcher is a web page with no address and no title
(`is_launcher`). It works on an empty navigator too. This fails if New
makes a terminal or a page with an address, puts the row elsewhere, in a
folder, or leaves the old selection or focus.

```rust
#[test]
fn new_makes_a_selected_launcher_row_at_the_end() {
    let mut n = sample();
    assert!(n.select("r2"));
    n.click(Side::Right);
    let id = n.new_launcher();
    assert_eq!(n.rows().len(), 5);
    assert_eq!(&n.rows()[..4], sample_rows().as_slice());
    let last = &n.rows()[4];
    assert_eq!(last.left.id, id);
    assert_eq!(last.left, Page { id: id.clone(), title: String::new(), url: String::new(), kind: Kind::Page });
    assert!(last.left.is_launcher());
    assert_eq!(last.folder, "");
    assert!(last.right.is_none());
    assert_eq!(n.selected(), Some(last.id.as_str()));
    assert_eq!(focus(&n), Side::Left);
    assert_eq!(focused(&n), Some(id));

    let mut empty = Navigator::new();
    let id = empty.new_launcher();
    assert_eq!(empty.rows().len(), 1);
    assert_eq!(focused(&empty), Some(id));
}
```

Only a web page with no address is the launcher: a page with one, and a
terminal, are not. This fails if `is_launcher` takes a terminal or a page
that has an address for the launcher.

```rust
#[test]
fn only_a_page_with_no_address_is_the_launcher() {
    let launcher = Page { id: "e1".into(), title: String::new(), url: String::new(), kind: Kind::Page };
    assert!(launcher.is_launcher());
    assert!(!Page { url: "https://a.example/".into(), ..launcher.clone() }.is_launcher());
    assert!(!Page { kind: Kind::Terminal, ..launcher }.is_launcher());
}
```

### The launcher's Terminal button

Choosing Terminal makes the launcher a terminal in its own row: the page
keeps its id, the row keeps its id and place, and the selection and focus
stay on it; nothing else changes. Choosing again, from what is now a
terminal, is refused. So is choosing from a web page that has an address,
from either side of a pair, and from an unknown id, and each leaves the
rows as they were (D118: nothing turns a page into a terminal). This fails
if the choice makes a new row or a new id, changes another page, or turns
anything but the launcher into a terminal.

```rust
#[test]
fn choosing_terminal_makes_only_the_launcher_a_terminal_in_its_row() {
    let mut n = sample();
    let id = n.new_launcher();
    let row = n.selected().unwrap().to_string();
    let before = n.rows().to_vec();
    let written = n.to_toml();
    assert!(n.choose_terminal(&id));
    assert_ne!(n.to_toml(), written, "the choice changes what is written, so main saves it");
    assert_eq!(n.rows().len(), before.len());
    assert_eq!(&n.rows()[..4], &before[..4]);
    let last = &n.rows()[4];
    assert_eq!(last.id, row);
    assert_eq!(last.left, Page { id: id.clone(), title: String::new(), url: String::new(), kind: Kind::Terminal });
    assert_eq!(n.selected(), Some(row.as_str()));
    assert_eq!(focused(&n), Some(id.clone()));

    let after = n.rows().to_vec();
    for other in [id.as_str(), "e1", "e2", "p1", "p2", "nope"] {
        assert!(!n.choose_terminal(other), "{other}");
        assert_eq!(n.rows(), after.as_slice(), "{other}");
    }
}
```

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
}
```

What is dropped on the launcher opens there (D143): the first URL in the
launcher's own page, which keeps its id and its row's place, and each of
the others in a new single row of its own, right after the launcher's row,
in the order given and in the same folder, with ids no other row or page
has, page first. The selection and the focus stay on the launcher's row,
which now shows the first URL. The launcher here sits in a folder in the
middle of the list, so "after its row" and "in its folder" can't pass by
appending at the end of the top level. This fails if the first URL goes
anywhere but the launcher, the others are put elsewhere or out of order,
or the selection moves.

```rust
#[test]
fn what_is_dropped_on_the_launcher_opens_there_and_in_rows_after_it() {
    let mut rows = sample_rows();
    let launcher = Page { id: "p5".into(), title: String::new(), url: String::new(), kind: Kind::Page };
    rows.insert(2, row("r5", "Local", launcher, None));
    let mut n = Navigator::from_rows(rows);
    assert!(n.select("r5"));
    let urls: Vec<String> = ["file:///a.html", "file:///b.html", "https://c.example/"].map(String::from).into();
    assert!(n.dropped("p5", &urls));
    assert_eq!(row_ids(&n), ["r1", "r2", "r5", "e5", "e7", "r3", "r4"]);
    let page = |id: &str, url: &str| Page { id: id.into(), title: String::new(), url: url.into(), kind: Kind::Page };
    assert_eq!(get(&n, "r5"), &row("r5", "Local", page("p5", "file:///a.html"), None));
    assert_eq!(get(&n, "e5"), &row("e5", "Local", page("e4", "file:///b.html"), None));
    assert_eq!(get(&n, "e7"), &row("e7", "Local", page("e6", "https://c.example/"), None));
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
    let before = n.rows().to_vec();
    let one = vec!["file:///a.html".to_string()];
    assert!(!n.dropped(&id, &[]), "nothing to open");
    assert_eq!(n.rows(), before.as_slice());
    for other in ["p1", "e1", "e2", "p2", "nope"] {
        assert!(!n.dropped(other, &one), "{other}");
        assert_eq!(n.rows(), before.as_slice(), "{other}");
    }
    assert!(n.dropped(&id, &one));
    let after = n.rows().to_vec();
    assert!(!n.dropped(&id, &one), "no longer the launcher");
    assert_eq!(n.rows(), after.as_slice());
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
    let mut want = sample_rows();
    assert_eq!(n.typed("https://a.example/"), "p1");
    let r1 = &n.rows()[0];
    assert_eq!(r1.left.kind, Kind::Page);
    assert_eq!(r1.left.url, "https://a.example/");
    assert_eq!(r1.left.title, "");
    want[0].left.kind = Kind::Page;
    want[0].left.url = "https://a.example/".to_string();
    want[0].left.title = String::new();
    assert_eq!(n.rows(), want.as_slice());
    assert_eq!(n.selected(), Some("r1"));
    assert_eq!(focused(&n).as_deref(), Some("p1"));

    // In a pair, the focused half is the one navigated.
    assert!(n.select("r2"));
    n.click(Side::Right);
    assert_eq!(n.typed("https://b.example/"), "e2");
    let r2 = get(&n, "r2");
    assert_eq!(r2.left, page("e1", Kind::Page));
    let mut e2 = page("e2", Kind::Page);
    e2.url = "https://b.example/".to_string();
    e2.title = String::new();
    assert_eq!(r2.right.as_ref(), Some(&e2));
    assert_eq!(r2.folder, "Local");
    assert_eq!(n.rows().len(), 4);
    assert_eq!(focus(&n), Side::Right);
    assert_eq!(focused(&n).as_deref(), Some("e2"));
}
```

With nothing selected, a typed URL makes a new page row at the end, at the
top level (folder `""`), selected and focused, and leaves the other rows
alone. This fails if `typed` with nothing selected changes an existing row
or doesn't select the new one.

```rust
#[test]
fn a_typed_url_with_nothing_selected_makes_a_new_row() {
    let mut n = sample();
    let id = n.typed("https://c.example/");
    assert_eq!(n.rows().len(), 5);
    assert_eq!(&n.rows()[..4], sample_rows().as_slice());
    let last = &n.rows()[4];
    assert_eq!(last.left.id, id);
    assert_eq!(last.left.kind, Kind::Page);
    assert_eq!(last.left.url, "https://c.example/");
    assert_eq!(last.folder, "");
    assert!(last.right.is_none());
    assert_eq!(n.selected(), Some(last.id.as_str()));
    assert_eq!(focused(&n), Some(id));

    let mut empty = Navigator::new();
    empty.typed("https://d.example/");
    assert_eq!(empty.rows().len(), 1);
}
```

### Moving a row

`to` is the row's place in the list after the move, clamped to the last
place. So moving the first of four rows to 1 swaps it with the second, where
"insert before the row now at 1" would leave the list as it was. The
selection and focus follow the row, and an unknown row is refused. This
fails if `to` is read as "insert before", if a large `to` panics instead of
clamping, or if the move changes a row or loses the selection.

```rust
#[test]
fn moving_a_row_reorders_and_clamps() {
    let mut n = sample();
    assert!(n.move_row("r1", 1));
    assert_eq!(row_ids(&n), ["r2", "r1", "r3", "r4"]);
    assert!(n.move_row("r3", 1));
    assert_eq!(row_ids(&n), ["r2", "r3", "r1", "r4"]);

    let mut n = sample();
    assert!(n.select("r2"));
    n.click(Side::Right);
    assert!(n.move_row("r4", 0));
    assert_eq!(row_ids(&n), ["r4", "r1", "r2", "r3"]);
    assert!(n.move_row("r4", 2));
    assert_eq!(row_ids(&n), ["r1", "r2", "r4", "r3"]);
    assert!(n.move_row("r1", 99));
    assert_eq!(row_ids(&n), ["r2", "r4", "r3", "r1"]);
    assert!(n.move_row("r2", 3));
    assert_eq!(row_ids(&n), ["r4", "r3", "r1", "r2"]);
    assert_eq!(n.selected(), Some("r2"));
    assert_eq!(focused(&n).as_deref(), Some("e2"));
    // The rows themselves are untouched.
    let mut rows = n.rows().to_vec();
    rows.sort_by(|a, b| a.id.cmp(&b.id));
    assert_eq!(rows, sample_rows());

    let before = snap(&n);
    assert!(!n.move_row("r9", 0));
    assert_eq!(snap(&n), before);
}
```

### Pairing

A single page paired into a single row lands on the side given, and its old
row, now empty, disappears. This fails if the side is ignored or swapped, or
if the emptied row is left behind.

```rust
#[test]
fn pairing_moves_a_page_onto_the_side_given() {
    let mut n = sample();
    assert!(n.pair("p2", "r1", Side::Left));
    assert_eq!(row_ids(&n), ["r1", "r2", "r3"]);
    assert_eq!(page_ids(get(&n, "r1")), ["p2", "p1"]);

    let mut n = sample();
    assert!(n.pair("p2", "r1", Side::Right));
    assert_eq!(page_ids(get(&n, "r1")), ["p1", "p2"]);
    assert_eq!(get(&n, "r1").right.as_ref().unwrap(), &page("p2", Kind::Page));
}
```

A page taken out of a pair leaves a single row in the same place, with the
remaining page on the left, whichever half was taken. The pages are moved
whole. This fails if taking the left page leaves the row with only a right
page, or if the row is removed.

```rust
#[test]
fn pairing_out_of_a_pair_leaves_a_single_row() {
    let mut n = sample();
    assert!(n.pair("e2", "r3", Side::Right));
    assert_eq!(row_ids(&n), ["r1", "r2", "r3", "r4"]);
    assert_eq!(page_ids(get(&n, "r2")), ["e1"]);
    assert_eq!(page_ids(get(&n, "r3")), ["e3", "e2"]);

    let mut n = sample();
    assert!(n.pair("e1", "r3", Side::Left));
    assert_eq!(row_ids(&n), ["r1", "r2", "r3", "r4"]);
    assert_eq!(get(&n, "r2").left, page("e2", Kind::Page));
    assert!(get(&n, "r2").right.is_none());
    assert_eq!(page_ids(get(&n, "r3")), ["e1", "e3"]);
}
```

When the page was the selected row's only page, that row disappears, the
row it was paired into becomes selected, and the focus is on the side where
it was dropped. This fails if the selection is left on the row that went,
which would leave nothing shown.

```rust
#[test]
fn pairing_the_selected_rows_only_page_selects_its_new_row() {
    for side in [Side::Left, Side::Right] {
        let mut n = sample();
        assert!(n.select("r4"));
        assert!(n.pair("p2", "r1", side));
        assert_eq!(n.selected(), Some("r1"));
        assert_eq!(focus(&n), side);
        assert_eq!(focused(&n).as_deref(), Some("p2"));
    }
}
```

When the page left a selected pair, the pair, now a single row, stays
selected with the focus on Left, whichever half was focused and whichever
half left. This fails if the selection follows the page out, or the focus
stays on Right.

```rust
#[test]
fn pairing_out_of_the_selected_pair_keeps_it_selected() {
    for (leaving, staying) in [("e1", "e2"), ("e2", "e1")] {
        for clicked in [Side::Left, Side::Right] {
            let mut n = sample();
            assert!(n.select("r2"));
            n.click(clicked);
            assert!(n.pair(leaving, "r3", Side::Right));
            assert_eq!(n.selected(), Some("r2"), "{leaving} left, {clicked:?} clicked");
            assert_eq!(focus(&n), Side::Left, "{leaving} left, {clicked:?} clicked");
            assert_eq!(focused(&n).as_deref(), Some(staying), "{leaving} left, {clicked:?} clicked");
        }
    }
}
```

Pairing is refused, with nothing changed, into a two-page row, into the
page's own row, into a row in another folder (G15), and with an unknown page
or row. The positive control is that after all of them a valid pairing still
succeeds. This fails if any of these checks is dropped from `pair`, or if a
refused pairing changes something before refusing.

```rust
#[test]
fn pairing_is_refused_where_it_cannot_apply() {
    let mut n = sample();
    assert!(n.select("r2"));
    n.click(Side::Right);
    let before = snap(&n);
    let refused = [
        ("p2", "r2", Side::Left),  // into a pair
        ("p1", "r1", Side::Right), // into its own single row
        ("e1", "r2", Side::Right), // into its own pair
        ("e3", "r1", Side::Left),  // Local into the top level
        ("p2", "r3", Side::Right), // top level into Local
        ("x9", "r1", Side::Left),  // unknown page
        ("p2", "x9", Side::Left),  // unknown row
    ];
    for (p, r, side) in refused {
        assert!(!n.pair(p, r, side), "pair({p}, {r}, {side:?})");
        assert_eq!(snap(&n), before, "pair({p}, {r}, {side:?})");
    }
    assert!(n.pair("p2", "r1", Side::Right));
}
```

### Unpairing

A pair becomes two single rows in its place, left page first, both in the
pair's folder. The left page stays in the original row, which keeps its id;
the right page goes into a new row, with a new id, right after it. On a
single row, or an unknown one, it is refused. This fails if the order or the
folder is wrong, if the new row reuses an id, or if a single row is
"unpaired".

```rust
#[test]
fn unpairing_makes_two_rows_left_first() {
    let mut n = sample();
    let before_ids: HashSet<String> = row_ids(&n).into_iter().collect();
    assert!(n.unpair("r2"));
    let rows = n.rows();
    assert_eq!(rows.len(), 5);
    assert_eq!(rows[0], sample_rows()[0]);
    assert_eq!(rows[1].left, page("e1", Kind::Page));
    assert_eq!(rows[2].left, page("e2", Kind::Page));
    assert!(rows[1].right.is_none() && rows[2].right.is_none());
    assert_eq!(rows[1].folder, "Local");
    assert_eq!(rows[2].folder, "Local");
    assert_eq!(&rows[3..], &sample_rows()[2..]);
    assert_eq!(rows[1].id, "r2");
    assert!(!before_ids.contains(&rows[2].id), "the new row's id {} is new", rows[2].id);

    let before = snap(&n);
    assert!(!n.unpair("r1"));
    assert!(!n.unpair("x9"));
    assert_eq!(snap(&n), before);
}
```

If the pair was selected, the original row stays selected, holding the left
page, with the focus on Left, whichever half was focused. If another row was
selected, it stays selected. This fails if unpairing moves the selection, or
leaves the focus on Right in what is now a single row.

```rust
#[test]
fn unpairing_the_selected_pair_keeps_its_left_selected() {
    for clicked in [Side::Left, Side::Right] {
        let mut n = sample();
        assert!(n.select("r2"));
        n.click(clicked);
        assert!(n.unpair("r2"));
        assert_eq!(n.selected(), Some("r2"), "{clicked:?} clicked");
        assert_eq!(focus(&n), Side::Left, "{clicked:?} clicked");
        assert_eq!(focused(&n).as_deref(), Some("e1"), "{clicked:?} clicked");
    }

    let mut n = sample();
    assert!(n.select("r4"));
    assert!(n.unpair("r2"));
    assert_eq!(n.selected(), Some("r4"));
    assert_eq!(focused(&n).as_deref(), Some("p2"));
}
```

### New pages from a page

A new page goes in a new row right after its opener's row, in its folder,
with the id it was given and the address, selected and focused: from the
right half of a pair too, and the right row however many there are. An
opener that is gone changes nothing. This fails if the row goes anywhere
else, takes another folder or id, or isn't the one selected.

```rust
#[test]
fn a_new_page_goes_in_a_row_after_its_opener() {
    let mut n = sample();
    assert!(n.select("r4"));
    let id = n.ids().take();
    assert!(n.open_after("e2", id.clone(), "https://new.example/"));
    let new = n.rows()[2].clone();
    assert_eq!(row_ids(&n)[..2], ["r1", "r2"]);
    assert_eq!(row_ids(&n)[3..], ["r3", "r4"]);
    assert_eq!(new.folder, "Local");
    assert_eq!((new.left.id.as_str(), new.left.url.as_str(), new.right.is_none()), (id.as_str(), "https://new.example/", true));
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
    assert_eq!(get(&n, "r2").left, page("e2", Kind::Page));
    assert!(get(&n, "r2").right.is_none());
    assert!(!n.close("p2"), "a closed page is gone");
}
```

When the selected row disappears, nothing is selected (D54), and `focus`
is Left, even if the right half was clicked before. The control: closing one
page of the selected pair keeps it selected, and closing a page in another
row leaves the selection alone. This fails if the selection outlives its
row, which `focus_at` would then fail to find.

```rust
#[test]
fn closing_the_selected_row_selects_nothing() {
    let mut n = sample();
    assert!(n.select("r2"));
    assert!(n.close("p2"));
    assert_eq!(n.selected(), Some("r2"));
    assert!(n.close("e1"));
    assert_eq!(n.selected(), Some("r2"));
    n.click(Side::Right);
    assert!(n.close("e2"));
    assert_eq!(n.selected(), None);
    assert_eq!(focus(&n), Side::Left);
    assert!(n.focused_page().is_none());
}
```

### Ids

Every page id is unique among the pages, every row id among the rows, and a
new id is never one already present. `all_page_ids` and `assert_ids_unique`
are used here and by the random tests below.

```rust
fn all_page_ids(n: &Navigator) -> Vec<String> {
    n.rows().iter().flat_map(page_ids).collect()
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
}
```

The rows here take ids a counter might reach next, so New, a typed URL and
unpairing are each checked against them, twenty times over. This fails if
`from_rows` stops counting some ids when it sets `next`, so a new id repeats
a present one.

```rust
#[test]
fn new_ids_never_repeat_present_ones() {
    let mut rows = sample_rows();
    for (i, id) in ["1", "2", "e4", "e5", "p3", "p4", "r5", "r6", "t1", "row1", "page1"].iter().enumerate() {
        rows.push(row(&format!("r{}", 10 + i), "", page(id, Kind::Page), None));
    }
    rows.push(row("e6", "", page("x1", Kind::Page), Some(page("x2", Kind::Page))));
    rows.push(row("3", "", page("x3", Kind::Page), None));
    rows.push(row("p5", "", page("x4", Kind::Page), None));
    let mut n = Navigator::from_rows(rows);
    assert_ids_unique(&n);

    for _ in 0..20 {
        let pages: HashSet<String> = all_page_ids(&n).into_iter().collect();
        let rows: HashSet<String> = row_ids(&n).into_iter().collect();
        let id = n.new_launcher();
        assert!(!pages.contains(&id), "new launcher reused {id}");
        let new_row = n.selected().unwrap().to_string();
        assert!(!rows.contains(&new_row), "new row reused {new_row}");
        assert_ids_unique(&n);

        // Close it so nothing is selected, then type: a new page row.
        assert!(n.close(&id));
        let pages: HashSet<String> = all_page_ids(&n).into_iter().collect();
        let rows: HashSet<String> = row_ids(&n).into_iter().collect();
        let id = n.typed("https://e.example/");
        assert!(!pages.contains(&id), "typed page reused {id}");
        assert!(!rows.contains(n.selected().unwrap()));
        assert_ids_unique(&n);
    }

    let rows: HashSet<String> = row_ids(&n).into_iter().collect();
    assert!(n.unpair("e6"));
    assert_ids_unique(&n);
    assert_eq!(row_ids(&n).len(), rows.len() + 1);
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
        n.click(Side::Right);
        n
    }] {
        let before = snap(&n);
        if n.selected().is_none() {
            n.click(Side::Right);
            n.click(Side::Left);
            assert_eq!(snap(&n), before);
        }
        for id in ["x9", "", "R1", "r1 ", "e1/"] {
            assert!(!n.select(id), "select({id:?})");
            assert!(!n.move_row(id, 0), "move_row({id:?})");
            assert!(!n.pair(id, "r1", Side::Left), "pair({id:?}, r1)");
            assert!(!n.pair("p2", id, Side::Left), "pair(p2, {id:?})");
            assert!(!n.unpair(id), "unpair({id:?})");
            assert!(!n.close(id), "close({id:?})");
            assert_eq!(snap(&n), before, "after {id:?}");
        }
    }
}
```

### Random operations

A fixed-seed sequence of a few thousand random operations, drawn from every
operation above, with ids picked from the current rows or unknown. After each
operation the model's invariants are checked:

- page ids are unique among pages, and row ids among rows;
- the selection is a row that exists, or none, and with none `focus` is
  Left;
- whenever a row is selected, the focused page is the page on the side
  `focus` names in that row, so a single row's focus is Left.

That no row is empty or holds more than two pages is not checked here: a
`Row` has one left page and an optional right one, so neither can be built.

The generator is a 64-bit linear congruential generator with Knuth's MMIX
constants. Its state is the one field.

```rust
struct Lcg(u64);
```

Its high bits are used, since the low ones of an LCG cycle quickly. `below`
gives a number below `n`, and `side` a side.

```rust
impl Lcg {
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        self.0 >> 33
    }

    fn below(&mut self, n: usize) -> usize {
        (self.next() % n as u64) as usize
    }

    fn side(&mut self) -> Side {
        if self.next().is_multiple_of(2) { Side::Left } else { Side::Right }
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

`check_invariants` checks the invariants above, naming the step.

```rust
fn check_invariants(n: &Navigator, step: usize) {
    assert_ids_unique(n);
    match n.selected() {
        None => assert_eq!(focus(n), Side::Left, "step {step}: nothing selected but the focus is Right"),
        Some(sel) => {
            let r = n.rows().iter().find(|r| r.id == sel).unwrap_or_else(|| panic!("step {step}: selected {sel} is gone"));
            let f = n.focused_page().unwrap_or_else(|| panic!("step {step}: a row is selected but no page is focused"));
            let on_side = match focus(n) {
                Side::Left => Some(&r.left),
                Side::Right => r.right.as_ref(),
            };
            assert_eq!(on_side, Some(f), "step {step}: focus {:?} in row {sel} is not the focused page {}", focus(n), f.id);
        }
    }
}
```

`row_of` finds the row holding a page.

```rust
fn row_of<'a>(n: &'a Navigator, page: &str) -> Option<&'a Row> {
    n.rows().iter().find(|r| page_ids(r).iter().any(|p| p == page))
}
```

Each operation's result is also checked against what the rules say it
should be, and an operation that returns false must have changed nothing.
New, a typed URL, pairing and unpairing are checked further, as their tests
above pin them: new rows are at the top level, a navigated page's title is
empty, pairing and unpairing move the selection and focus as stated, and an
unpaired row keeps its id with the right page in a new row after it. This
fails on any sequence of operations that breaks an invariant or a rule,
including orders of operations the tests above don't try.

The test is a loop of steps: draw an operation, apply it with the checks of
its own rule, and check the result and the invariants.

```rust
#[test]
fn random_operations_keep_the_invariants() {
    let mut rng = Lcg(0x005e_ed0f_a117_e575);
    let mut n = sample();
    check_invariants(&n, 0);
    for step in 1..=5000 {
        let before = snap(&n);
        let rows = row_ids(&n);
        let pages = all_page_ids(&n);
        // Keep the list from growing without bound: past 12 rows, close.
        let op = if rows.len() > 12 { 8 } else { rng.below(9) };
        let (ok, expected) = random_step(&mut n, &mut rng, op, &before, &rows, &pages, step);
        assert_eq!(ok, expected, "step {step}: op {op} returned {ok}");
        if !ok {
            assert_eq!(snap(&n), before, "step {step}: op {op} returned false but changed something");
        }
        check_invariants(&n, step);
    }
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
            n.click(rng.side());
            (true, true)
        }
        2 => step_new(n, step),
        3 => step_typed(n, before, step),
        4 => {
            let r = pick(rng, rows);
            let to = rng.below(rows.len() + 3);
            (n.move_row(&r, to), rows.contains(&r))
        }
        5 => step_pair(n, rng, before, rows, pages, step),
        6 => step_unpair(n, rng, before, rows, step),
        7 => {
            // Unknown ids into every operation that takes one.
            let ok = n.select("nope") | n.move_row("nope", 0) | n.pair("nope", "nope", Side::Left) | n.unpair("nope") | n.close("nope");
            (ok, false)
        }
        _ => {
            let p = pick(rng, pages);
            (n.close(&p), pages.contains(&p))
        }
    }
}
```

New: the new launcher is focused, in the last row, which is selected and at
the top level.

```rust
fn step_new(n: &mut Navigator, step: usize) -> (bool, bool) {
    let id = n.new_launcher();
    assert_eq!(focused(n), Some(id), "step {step}");
    let last = n.rows().last().unwrap();
    assert_eq!(n.selected(), Some(last.id.as_str()), "step {step}");
    assert_eq!(last.folder, "", "step {step}");
    (true, true)
}
```

A typed URL: with a page focused, that page is navigated, with an empty
title, and the selection and the number of rows stay; with nothing selected,
a new top-level row at the end is selected. Either way the focused page has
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
            assert_eq!(n.rows().len(), before.rows.len(), "step {step}");
        }
        None => {
            let last = n.rows().last().unwrap();
            assert_eq!(last.left.id, page, "step {step}");
            assert_eq!(last.folder, "", "step {step}");
            assert_eq!(n.selected(), Some(last.id.as_str()), "step {step}");
        }
    }
    assert_eq!(n.focused_page().unwrap().url, "https://r.example/", "step {step}");
    (true, true)
}
```

Pairing: it should succeed exactly when the page and the row exist, are
different rows, the row has a free side, and both are in the same folder.
When it succeeds, the page is on the side given, and the selection and
focus move as the pairing tests pin.

```rust
fn step_pair(n: &mut Navigator, rng: &mut Lcg, before: &Snapshot, rows: &[String], pages: &[String], step: usize) -> (bool, bool) {
    let p = pick(rng, pages);
    let r = pick(rng, rows);
    let side = rng.side();
    let from = row_of(n, &p).map(|x| (x.id.clone(), x.right.is_some()));
    let expected = match (row_of(n, &p), n.rows().iter().find(|x| x.id == r)) {
        (Some(from), Some(into)) => from.id != into.id && into.right.is_none() && from.folder == into.folder,
        _ => false,
    };
    let ok = n.pair(&p, &r, side);
    if ok {
        let into = get(n, &r);
        let landed = match side {
            Side::Left => &into.left.id,
            Side::Right => &into.right.as_ref().unwrap().id,
        };
        assert_eq!(landed, &p, "step {step}");
        let (from, was_pair) = from.unwrap();
        if before.selected.as_deref() == Some(r.as_str()) {
            assert_eq!(n.selected(), Some(r.as_str()), "step {step}");
            assert_eq!(focus(n), side, "step {step}");
            assert_eq!(focused(n), Some(p.clone()), "step {step}");
        }
        if before.selected.as_deref() == Some(from.as_str()) {
            if was_pair {
                assert_eq!(n.selected(), Some(from.as_str()), "step {step}");
                assert_eq!(focus(n), Side::Left, "step {step}");
            } else {
                assert_eq!(n.selected(), Some(r.as_str()), "step {step}");
                assert_eq!(focus(n), side, "step {step}");
                assert_eq!(focused(n), Some(p.clone()), "step {step}");
            }
        }
    }
    (ok, expected)
}
```

Unpairing: it should succeed exactly on a pair. When it does, the row keeps
its id and left page, the right page is in a new single row right after it
in the same folder, and a selected pair stays selected with the focus on
Left.

```rust
fn step_unpair(n: &mut Navigator, rng: &mut Lcg, before: &Snapshot, rows: &[String], step: usize) -> (bool, bool) {
    let r = pick(rng, rows);
    let expected = n.rows().iter().any(|x| x.id == r && x.right.is_some());
    let ok = n.unpair(&r);
    if ok {
        let i = before.rows.iter().position(|x| x.id == r).unwrap();
        let old = &before.rows[i];
        let (kept, made) = (&n.rows()[i], &n.rows()[i + 1]);
        assert_eq!(kept.id, r, "step {step}");
        assert_eq!(&kept.left, &old.left, "step {step}");
        assert!(kept.right.is_none(), "step {step}");
        assert_eq!(Some(&made.left), old.right.as_ref(), "step {step}");
        assert!(made.right.is_none(), "step {step}");
        assert_eq!(made.folder, old.folder, "step {step}");
        assert_eq!(kept.folder, old.folder, "step {step}");
        if before.selected.as_deref() == Some(r.as_str()) {
            assert_eq!(n.selected(), Some(r.as_str()), "step {step}");
            assert_eq!(focus(n), Side::Left, "step {step}");
        }
    }
    (ok, expected)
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

An empty URL is refused, and the page keeps its address, so a page that has
one never becomes the launcher (D118). This fails if `set_url` lets a page's
address be emptied.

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
spaces, is no change. A title that is empty after trimming is ignored, and
the page keeps its old one. This fails if the title is compared before
trimming, or if a blank title replaces a real one.

```rust
#[test]
fn set_title_trims_and_only_a_new_value_changes_it() {
    let mut n = sample();
    assert!(saves(&mut n, |n| n.set_title("e2", "  Docs  ")));
    assert_eq!(title_of(&n, "e2"), "Docs");
    assert!(!saves(&mut n, |n| n.set_title("e2", "Docs")));
    assert!(!saves(&mut n, |n| n.set_title("e2", "\tDocs\n")));
    for blank in ["", "   ", "\n\t "] {
        assert!(!saves(&mut n, |n| n.set_title("e2", blank)), "{blank:?}");
        assert_eq!(title_of(&n, "e2"), "Docs");
    }
    assert!(saves(&mut n, |n| n.set_title("p1", "Terminal")));
    assert_eq!(title_of(&n, "p1"), "Terminal");
    assert_eq!(title_of(&n, "e1"), "e1", "only that page changed");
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
    let rows = n.rows().to_vec();
    for id in ["e99", "r2", "", "E1"] {
        assert!(!saves(&mut n, |n| n.set_url(id, "https://other.example/")), "{id}");
        assert!(!saves(&mut n, |n| n.set_title(id, "Other")), "{id}");
    }
    assert_eq!(n.rows(), rows.as_slice());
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
first `@` (`home:pw@1.2.3.4`, cut at its colon to `home`) would turn the
input into a non-address instead of a URL refused for its credentials. This
fails if `typed_host` looks for the first `@` instead of the last.

```rust
#[test]
fn credentials_holding_an_at_end_at_the_last_at() {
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
(at least 200 pixels), and the pane and content together fill the width.
This is the test that fails if `PANE_WIDTH` grows too close to `MIN_WIDTH`.

```rust
#[test]
fn the_pane_leaves_room_at_the_minimum_width() {
    let l = arrange(MIN_WIDTH, MIN_HEIGHT, true, Content::None);
    assert!(l.area.width >= 200);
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

The tests below pin down `arrange` and `ratio_at`: a row of none, one or two
pages (D37, D54), the split's divider and its drag (D39, spike T3), and the
minimum page width. A few helpers first.

`split` arranges a split at `ratio`.

```rust
fn split(w: u32, h: u32, pane_open: bool, ratio: f64) -> Arrangement {
    arrange(w, h, pane_open, Content::Split { ratio })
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
and no overlap.

```rust
fn assert_tiles(a: &Arrangement) {
    let (l, d, r) = (a.left.expect("left"), a.divider.expect("divider"), a.right.expect("right"));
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
    let (l, r) = (a.left.unwrap().width, a.right.unwrap().width);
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
    let got = a.left.unwrap().width as f64;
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
            for content in [Content::None, Content::Single, Content::Split { ratio: 0.5 }, Content::Split { ratio: 0.8 }] {
                let a = arrange(w, h, pane_open, content);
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
            assert!(a.left.unwrap().width.abs_diff(a.right.unwrap().width) <= 1, "{a:?}");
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
    assert!(a.left.unwrap().width.abs_diff(300) <= 1, "{a:?}");
    assert!(a.right.unwrap().width.abs_diff(900) <= 1, "{a:?}");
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
        assert_eq!(a.left.unwrap().width, MIN_PAGE_WIDTH, "ratio {ratio}");
    }
    for ratio in [1.0, 1.75, 1e9, f64::INFINITY] {
        let a = split(1200, 800, false, ratio);
        assert_tiles(&a);
        assert_eq!(a.right.unwrap().width, MIN_PAGE_WIDTH, "ratio {ratio}");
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
    let d = a.divider.unwrap();
    d.x as f64 + d.width as f64 / 2.0
}
```

The same x is a different ratio with the pane open, since the area then
starts at the pane's edge: at x = 700 in a 1200-pixel window, the left page
is 697 pixels with the pane closed and 437 with it open. This fails if
`ratio_at` ignores the pane, or centres the divider's edge rather than its
middle.

```rust
#[test]
fn dragging_centres_the_divider_on_the_pointer() {
    let closed = split(1200, 800, false, ratio_at(1200, false, 700.0));
    let open = split(1200, 800, true, ratio_at(1200, true, 700.0));
    assert!((divider_centre(&closed) - 700.0).abs() <= 1.0, "{closed:?}");
    assert!((divider_centre(&open) - 700.0).abs() <= 1.0, "{open:?}");
    assert!(closed.left.unwrap().width.abs_diff(697) <= 1, "{closed:?}");
    assert!(open.left.unwrap().width.abs_diff(437) <= 1, "{open:?}");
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
        assert!(a.left.unwrap().width.abs_diff(a.right.unwrap().width) <= 1, "{a:?}");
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
            assert_eq!(split(1200, 800, pane_open, ratio).left.unwrap().width, MIN_PAGE_WIDTH, "x {x}");
        }
        for x in [1e9, 1e300, f64::INFINITY, 1200.0, 5000.0] {
            let ratio = ratio_at(1200, pane_open, x);
            assert!((ratio - hi).abs() < 1e-9, "x {x}: ratio {ratio}, want {hi}");
            assert_eq!(split(1200, 800, pane_open, ratio).left.unwrap().width, avail - MIN_PAGE_WIDTH, "x {x}");
        }
    }
}
```

A NaN x gives 0.5, at any geometry: wide, narrow, and below the minimum.
This fails if a NaN x reaches the clamp, which passes NaN through.

```rust
#[test]
fn a_nan_drag_gives_fifty_fifty() {
    for pane_open in [false, true] {
        for w in [0, MIN_WIDTH, 700, 1200, 2560] {
            assert_eq!(ratio_at(w, pane_open, f64::NAN), 0.5, "w {w}, pane {pane_open}");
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
        for w in [700, 1000, 1200, 1679, 2560] {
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
        assert!(a.left.unwrap().width.abs_diff(a.right.unwrap().width) <= 1, "{a:?}");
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
                    let (l, r) = (a.left.unwrap(), a.right.unwrap());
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
            assert_eq!((a.left, a.divider, a.right), (Some(area), None, None));
            let a = arrange(w, 800, pane_open, Content::None);
            assert_eq!((a.area, a.left, a.divider, a.right), (area, None, None, None));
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
            assert_eq!(arrange(w, 800, pane_open, Content::Single).left, Some(area));
            for ratio in RATIOS.into_iter().chain([f64::NAN]) {
                let a = split(w, 800, pane_open, ratio);
                assert_tiles(&a);
                assert_minimums(&a);
            }
            for x in [f64::NEG_INFINITY, 0.0, w as f64 / 2.0, w as f64, f64::INFINITY, f64::NAN] {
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
    assert_eq!(
        parse(r#"{"type":"navigate","input":"example.com"}"#),
        Some(ChromeMessage::Navigate { input: "example.com".into() })
    );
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
    assert_eq!(parse(r#"{"type":"navigate","input":"a","target":"x"}"#), None);
    assert_eq!(parse(r#"{"kind":"back"}"#), None);
}
```

A non-string or missing `input`, and a blank one, are dropped. This fails if
`parse` stops refusing a blank `input`.

```rust
#[test]
fn drops_wrong_types() {
    assert_eq!(parse(r#"{"type":"navigate","input":42}"#), None);
    assert_eq!(parse(r#"{"type":"navigate"}"#), None);
    assert_eq!(parse(r#"{"type":"navigate","input":"   "}"#), None);
}
```

A navigate whose input is longer than a URL may be is dropped, and so is a
message that is valid apart from its size; each at exactly its limit is
kept. This fails if either size check is dropped from `parse` or
`parse_within`, or is off by one.

```rust
#[test]
fn drops_oversized_input() {
    let long_url = format!(r#"{{"type":"navigate","input":"{}"}}"#, "a".repeat(MAX_URL + 1));
    assert_eq!(parse(&long_url), None);
    let at_limit = "a".repeat(MAX_URL);
    let raw = format!(r#"{{"type":"navigate","input":"{at_limit}"}}"#);
    assert_eq!(parse(&raw), Some(ChromeMessage::Navigate { input: at_limit }));
    let full = format!("{:<1$}", r#"{"type":"back"}"#, MAX_MESSAGE_BYTES);
    assert_eq!(full.len(), MAX_MESSAGE_BYTES);
    assert_eq!(parse(&full), Some(ChromeMessage::Back {}));
    // Valid apart from its size: only the size check can drop it.
    let huge = format!(r#"{{"type":"back"}}{}"#, " ".repeat(MAX_MESSAGE_BYTES));
    assert!(serde_json::from_str::<serde_json::Value>(&huge).is_ok());
    assert_eq!(parse(&huge), None);
}
```

### The menu pane

The pane's messages are the navigator's operations (D37, D40, D41, D43):
`ready`, `select` a row, `new`, `move` a row to a place, `pair` a page into
a row on a side, `unpair` a row, and `close` a page. Each shape parses into
its variant, with its fields as given, in any order. A side is `left` or
`right`, read into the navigator's own `Side`. The longest id `valid_id`
takes, nine digits, is accepted. This fails if a message the pane sends no
longer parses.

```rust
#[test]
fn each_pane_message_parses() {
    assert_eq!(parse_pane(r#"{"type":"ready"}"#), Some(PaneMessage::Ready {}));
    assert_eq!(parse_pane(r#"{"type":"select","row":"e2"}"#), Some(PaneMessage::Select { row: "e2".into() }));
    assert_eq!(parse_pane(r#"{"type":"new"}"#), Some(PaneMessage::New {}));
    assert_eq!(parse_pane(r#"{"type":"move","row":"e4","to":0}"#), Some(PaneMessage::Move { row: "e4".into(), to: 0 }));
    assert_eq!(parse_pane(r#"{"type":"move","row":"e4","to":7}"#), Some(PaneMessage::Move { row: "e4".into(), to: 7 }));
    assert_eq!(
        parse_pane(r#"{"type":"pair","page":"e3","row":"e2","side":"left"}"#),
        Some(PaneMessage::Pair { page: "e3".into(), row: "e2".into(), side: Side::Left })
    );
    assert_eq!(
        parse_pane(r#"{"type":"pair","page":"e3","row":"e2","side":"right"}"#),
        Some(PaneMessage::Pair { page: "e3".into(), row: "e2".into(), side: Side::Right })
    );
    assert_eq!(parse_pane(r#"{"type":"unpair","row":"e2"}"#), Some(PaneMessage::Unpair { row: "e2".into() }));
    assert_eq!(parse_pane(r#"{"type":"close","page":"e1"}"#), Some(PaneMessage::Close { page: "e1".into() }));
    // Fields in another order are the same message.
    assert_eq!(
        parse_pane(r#"{"side":"right","row":"e2","page":"e3","type":"pair"}"#),
        Some(PaneMessage::Pair { page: "e3".into(), row: "e2".into(), side: Side::Right })
    );
    // The longest id `valid_id` takes: nine digits.
    assert_eq!(parse_pane(r#"{"type":"close","page":"e999999999"}"#), Some(PaneMessage::Close { page: "e999999999".into() }));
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
            format!(r#"{{"type":"pair","page":{id},"row":"e2","side":"left"}}"#),
            format!(r#"{{"type":"pair","page":"e3","row":{id},"side":"left"}}"#),
            format!(r#"{{"type":"unpair","row":{id}}}"#),
            format!(r#"{{"type":"close","page":{id}}}"#),
        ];
        for raw in &messages {
            assert_eq!(parse_pane(raw), None, "{raw}");
        }
    }
    // An id must be a string.
    assert_eq!(parse_pane(r#"{"type":"select","row":2}"#), None);
    assert_eq!(parse_pane(r#"{"type":"close","page":null}"#), None);
    assert_eq!(parse_pane(r#"{"type":"close","page":["e1"]}"#), None);
}
```

A side is exactly `left` or `right`; anything else, in another case or of
another type, is refused, and so is a missing side. This fails if `Side`'s
names stop being exact.

```rust
#[test]
fn a_bad_side_is_refused() {
    for side in [r#""Left""#, r#""RIGHT""#, r#""middle""#, r#""""#, r#""l""#, "0", "1", "true", "null", r#"["left"]"#] {
        let raw = format!(r#"{{"type":"pair","page":"e3","row":"e2","side":{side}}}"#);
        assert_eq!(parse_pane(&raw), None, "{raw}");
    }
    assert_eq!(parse_pane(r#"{"type":"pair","page":"e3","row":"e2"}"#), None, "a missing side");
}
```

A place to move a row to is a non-negative integer; a negative number, a
fraction, a number written as a float, a string or a missing place is
refused. This fails if `to` is read loosely, for instance as a float.

```rust
#[test]
fn a_bad_place_is_refused() {
    for to in ["-1", "-0.5", "1.5", "1.0", "1e2", r#""1""#, "null", "true", "[1]"] {
        let raw = format!(r#"{{"type":"move","row":"e2","to":{to}}}"#);
        assert_eq!(parse_pane(&raw), None, "{raw}");
    }
    assert_eq!(parse_pane(r#"{"type":"move","row":"e2"}"#), None, "a missing place");
}
```

A message with a field its variant doesn't have is refused, the field-less
`ready` and `new` included, and so is one missing a field it needs. This
fails if `deny_unknown_fields` is removed from the pane's messages, or
`ready` or `new` is written without braces.

```rust
#[test]
fn extra_or_missing_fields_are_refused() {
    for raw in [
        r#"{"type":"ready","row":"e2"}"#,
        r#"{"type":"new","kind":"page"}"#,
        r#"{"type":"new","url":"https://example.com"}"#,
        r#"{"type":"select","row":"e2","side":"left"}"#,
        r#"{"type":"select","row":"e2","page":"e1"}"#,
        r#"{"type":"move","row":"e2","to":0,"folder":"x"}"#,
        r#"{"type":"pair","page":"e3","row":"e2","side":"left","to":0}"#,
        r#"{"type":"unpair","row":"e2","side":"left"}"#,
        r#"{"type":"close","page":"e1","row":"e2"}"#,
        r#"{"type":"close","page":"e1","id":"e1"}"#,
        r#"{"type":"select"}"#,
        r#"{"type":"select","page":"e1"}"#,
        r#"{"type":"move","to":0}"#,
        r#"{"type":"pair","row":"e2","side":"left"}"#,
        r#"{"type":"pair","page":"e3","side":"left"}"#,
        r#"{"type":"unpair"}"#,
        r#"{"type":"close"}"#,
        r#"{"type":"close","row":"e2"}"#,
    ] {
        assert_eq!(parse_pane(raw), None, "{raw}");
    }
}
```

The pane's old messages are gone: `show`, `new-page`, `new-terminal`,
`delete`, and `close` by `id`. Their names in other cases, and the variant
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
    for raw in [r#"{"type":"select","row":"e2"}"#, r#"{"type":"new"}"#, r#"{"type":"close","page":"e1"}"#] {
        assert_eq!(parse(raw), None, "the bar can't send pane messages: {raw}");
        assert_eq!(parse_terminal(raw), None, "a terminal can't send pane messages: {raw}");
    }
}
```

### The launcher's messages

The launcher (D118) may say it is `ready`, or that the user chose
`terminal`. Each parses; with a field beside the type, of another case,
another view's message, not an object, or over the size limit, it is
dropped, and the launcher's messages are not accepted from the bar, the
pane or a terminal. This fails if the launcher can send anything more, or
another view can send the launcher's.

```rust
#[test]
fn the_launchers_messages_parse_and_nothing_else_does() {
    assert_eq!(parse_launcher(r#"{"type":"ready"}"#), Some(LauncherMessage::Ready {}));
    assert_eq!(parse_launcher(r#"{"type":"terminal"}"#), Some(LauncherMessage::Terminal {}));
    let padded = format!(r#"{{"type":"terminal"{}}}"#, " ".repeat(MAX_MESSAGE_BYTES));
    for raw in [
        r#"{"type":"terminal","page":"e1"}"#,
        r#"{"type":"terminal","kind":"terminal"}"#,
        r#"{"type":"Terminal"}"#,
        r#"{"type":"new"}"#,
        r#"{"type":"navigate","input":"x"}"#,
        r#"{"type":"input","data":"x"}"#,
        r#"["terminal"]"#,
        r#""terminal""#,
        r#"{"type":"terminal","type":"terminal"}"#,
        padded.as_str(),
    ] {
        assert_eq!(parse_launcher(raw), None, "{raw:.60}");
    }
    assert_eq!(parse_launcher(&format!(r#"{{"type":"terminal"}}{}"#, " ".repeat(MAX_MESSAGE_BYTES - 19))), Some(LauncherMessage::Terminal {}),
        "control: at the limit, it is read");
    assert_eq!(parse(r#"{"type":"terminal"}"#), None, "the bar can't send the launcher's message");
    assert_eq!(parse_pane(r#"{"type":"terminal"}"#), None, "the pane can't send the launcher's message");
    assert_eq!(parse_terminal(r#"{"type":"terminal"}"#), None, "a terminal can't send the launcher's message");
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
    assert_eq!(parse(&raw), Some(ChromeMessage::Navigate { input: url }));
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
    assert_eq!(parse(r#"{"type":"navigate","input":"example.com"}"#), Some(ChromeMessage::Navigate { input: "example.com".into() }));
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
    assert_eq!(parse_pane(r#"{"type":"new"}"#), Some(PaneMessage::New {}));
    assert_eq!(parse_pane(r#"{"type":"select","row":"e2"}"#), Some(PaneMessage::Select { row: "e2".into() }));
    assert_eq!(parse_pane(r#"{"type":"close","page":"e1"}"#), Some(PaneMessage::Close { page: "e1".into() }));
    assert_eq!(parse_pane(r#"{"type":"move","row":"e2","to":0}"#), Some(PaneMessage::Move { row: "e2".into(), to: 0 }));
    assert_eq!(
        parse_pane(r#"{"type":"pair","page":"e1","row":"e2","side":"left"}"#),
        Some(PaneMessage::Pair { page: "e1".into(), row: "e2".into(), side: Side::Left })
    );
    for raw in [
        r#"["ready"]"#,
        r#"["new"]"#,
        r#"["select","e2"]"#,
        r#"["close","e1"]"#,
        r#"["move","e2",0]"#,
        r#"["pair","e1","e2","left"]"#,
        r#"["unpair","e2"]"#,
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
    assert_eq!(parse_terminal(r#"{"type":"paste","data":"x"}"#), Some(TerminalMessage::Paste { data: "x".into() }));
    assert_eq!(parse_terminal(r#"{"type":"ack","bytes":5}"#), Some(TerminalMessage::Ack { bytes: 5 }));
    for raw in [r#"["ready"]"#, r#"["resize",80,24]"#, r#"["input","ls\n"]"#, r#"["paste","x"]"#, r#"["ack",5]"#] {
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

With nothing selected there are no views; a single row has one and no
divider; a pair has both, split 50/50. This fails if the layout arranges a
row of none or one page as a split.

```rust
#[test]
fn the_layout_arranges_what_is_shown() {
    let mut ui = sample_ui();
    let a = ui.layout(1200, 800);
    assert_eq!((a.left, a.divider, a.right), (None, None, None));
    ui.rows.select("r3");
    let a = ui.layout(1200, 800);
    assert_eq!((a.left, a.divider, a.right), (Some(a.area), None, None));
    ui.rows.select("r2");
    assert_eq!(ui.layout(1200, 800), split(1200, 800, false, 0.5));
}
```

A drag of a pair's divider moves the split, and says so; the same position
again moves nothing. Without a pair shown, a drag moves nothing. The split
is kept while the pair stays shown, and goes back to 50/50 once another row
was selected in between. This fails if a drag reports wrongly, the split
isn't kept, or it isn't reset.

```rust
#[test]
fn the_divider_moves_the_split_until_what_is_shown_changes() {
    let mut ui = sample_ui();
    ui.rows.select("r3");
    assert!(!ui.drag_divider(1200, 400.0), "a single row has no divider");
    ui.rows.select("r2");
    let half = ui.layout(1200, 800);
    assert!(ui.drag_divider(1200, 400.0));
    assert!(!ui.drag_divider(1200, 400.0), "the same position");
    let dragged = ui.layout(1200, 800);
    assert_eq!(dragged, split(1200, 800, false, ratio_at(1200, false, 400.0)));
    assert_ne!(dragged, half);
    assert_eq!(ui.layout(1200, 800), dragged, "kept while the pair is shown");
    ui.rows.select("r3");
    ui.layout(1200, 800);
    ui.rows.select("r2");
    assert_eq!(ui.layout(1200, 800), half, "reset after another row");
}
```

### The bar's state

`bar_of` is the bar's state with `selected` selected (or nothing) and the
page as given, from a fresh `Ui`, so nothing was sent before.

```rust
fn bar_of(selected: Option<&str>, page: BarPage) -> ChromeState {
    let mut ui = sample_ui();
    if let Some(r) = selected {
        assert!(ui.rows.select(r));
    }
    ui.bar(page, "").expect("the first state is sent")
}
```

The empty page is a focused web page with no address, not loading and
never asked for one; each of those taken away in turn, or a terminal, or
nothing selected, is not the empty page. `terminal` and `nothing_shown`
say which. This fails if any one condition is dropped or inverted.

```rust
#[test]
fn the_empty_page_is_a_web_page_with_no_address_yet() {
    let s = bar_of(Some("r4"), BarPage::default());
    assert!(s.empty_page && !s.terminal && !s.nothing_shown, "{s:?}");
    let s = bar_of(Some("r1"), BarPage::default());
    assert!(!s.empty_page && s.terminal && !s.nothing_shown, "{s:?}");
    let s = bar_of(None, BarPage::default());
    assert!(!s.empty_page && !s.terminal && s.nothing_shown, "{s:?}");
    let pages = [
        BarPage { url: "https://a.example/".into(), ..BarPage::default() },
        BarPage { loading: true, ..BarPage::default() },
        BarPage { requested: true, ..BarPage::default() },
    ];
    for page in pages {
        assert!(!bar_of(Some("r4"), page).empty_page);
    }
}
```

A state the same as the last one sent isn't sent again, unless it has a
notice: a notice is always sent. A changed state is sent. This fails if an
unchanged state is sent, or a new one or a notice isn't.

```rust
#[test]
fn the_bar_is_sent_a_state_only_when_it_changed_or_has_a_notice() {
    let mut ui = sample_ui();
    assert!(ui.bar(BarPage::default(), "").is_some(), "the first");
    assert!(ui.bar(BarPage::default(), "").is_none(), "the same again");
    assert_eq!(ui.bar(BarPage::default(), "n").map(|s| s.notice), Some("n".to_string()));
    assert!(ui.bar(BarPage::default(), "n").is_some(), "the same notice again");
    ui.pane_open = true;
    assert!(ui.bar(BarPage::default(), "").is_some_and(|s| s.pane_open), "changed");
}
```

### The pane's state

The pane is sent every row, with the selected one marked, each page with
its detail line and whether it runs, and the notice. A web page with no
address yet, added to the sample as `r5`, has the detail "Empty"; a local
file, `r6`, has "Local file", not "Empty", although it has no host either
(D90). This fails if a row is marked wrongly, a detail line is wrong, or the
state is not the rows.

```rust
#[test]
fn the_pane_is_sent_the_rows_and_the_notice() {
    let mut rows = sample_rows();
    rows.push(row("r5", "", Page { url: String::new(), ..page("p3", Kind::Page) }, None));
    rows.push(row("r6", "", Page { url: "file:///home/u/notes/index.html".into(), ..page("p4", Kind::Page) }, None));
    let mut ui = Ui::new(Navigator::from_rows(rows), "a notice".to_string());
    ui.rows.select("r2");
    let s = ui.pane(|id| id == "e2");
    assert_eq!(s.notice, "a notice");
    let rows: Vec<(&str, bool)> = s.rows.iter().map(|r| (r.id.as_str(), r.selected)).collect();
    assert_eq!(rows, [("r1", false), ("r2", true), ("r3", false), ("r4", false), ("r5", false), ("r6", false)]);
    let pane_page = |id: &str, detail: &str, running| PanePage { id: id.into(), title: id.into(), detail: detail.into(), running };
    assert_eq!(s.rows[0].left, pane_page("p1", "Terminal", false));
    assert_eq!(s.rows[1].left, pane_page("e1", "e1.example", false));
    assert_eq!(s.rows[1].right, Some(pane_page("e2", "e2.example", true)));
    assert_eq!(s.rows[1].folder, "Local");
    assert_eq!(s.rows[4].left, pane_page("p3", "Empty", false));
    assert_eq!(s.rows[5].left, pane_page("p4", "Local file", false));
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
    n.user_started();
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
    n.user_started();
    assert!(n.commit("https://c.example/"), "the user's commit");
    assert!(!n.commit("https://d.example/"), "the mark was used up");
}
```

A stopped or failed load clears the mark, so the page's next commit isn't
taken as the user's. This fails if `cancel` leaves the mark.

```rust
#[test]
fn cancel_clears_the_mark() {
    let mut n = ViewNavigator::default();
    n.commit("https://a.example/");
    n.user_started();
    n.cancel();
    assert!(!n.commit("https://b.example/"));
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

These tests check `navigator.toml` version 2 (D44): the rows survive the
file, nothing else is written, a version-1 file is converted, a damaged file
is reported, ids made after loading are new, and the file's text changes
exactly when the rows do. Last, `NavigatorFile` reads and saves the file in
a temporary folder: keeping a damaged file aside, writing only when the
text changed, and a failed save. The integration scenarios
`navigator-writes`, `relaunch-rows` and `out-of-range-ids` check the same
through main.

### Fixtures

The navigator's sample above has ids the file refuses (`r1`, `p1`), so the
file tests use their own rows, every id of the form `valid_id` accepts: a
terminal row, a pair in a folder, a single row in the same folder, and a
pair with a terminal on the right. The ids are out of order and skip, and
the highest belongs to a row.

```rust
fn file_rows() -> Vec<Row> {
    vec![
        row("e1", "", page("e2", Kind::Terminal), None),
        row("e3", "Local", page("e4", Kind::Page), Some(page("e5", Kind::Page))),
        row("e6", "Local", page("e9", Kind::Page), None),
        row("e12", "", page("e8", Kind::Page), Some(page("e7", Kind::Terminal))),
    ]
}
```

`file_sample` is a navigator holding them.

```rust
fn file_sample() -> Navigator {
    Navigator::from_rows(file_rows())
}
```

`reload` writes a navigator to the file's text and reads it back, failing
with the text if it doesn't read.

```rust
fn reload(n: &Navigator) -> Navigator {
    Navigator::from_toml(&n.to_toml()).unwrap_or_else(|e| panic!("{e:?} reading\n{}", n.to_toml()))
}
```

Every id in a navigator, pages and rows together.

```rust
fn all_ids(n: &Navigator) -> HashSet<String> {
    all_page_ids(n).into_iter().chain(row_ids(n)).collect()
}
```

`random_op` applies one random operation, drawn from every operation the
model has, with ids picked from the current rows or unknown. Typed URLs
(`URLS`) include text that TOML has to escape. As in the invariants test,
the list is kept from growing past 12 rows by closing.

```rust
const URLS: [&str; 6] = [
    "https://r.example/",
    "https://x/\"quoted\"\\back",
    "https://x/[[row]]",
    "line\nbreak",
    "https://x/\u{202e}rtl'''",
    "",
];
```

```rust
fn random_op(n: &mut Navigator, rng: &mut Lcg) {
    let rows = row_ids(n);
    let pages = all_page_ids(n);
    let op = if rows.len() > 12 { 7 } else { rng.below(8) };
    match op {
        0 => {
            n.select(&pick(rng, &rows));
        }
        1 => n.click(rng.side()),
        2 => {
            let id = n.new_launcher();
            if rng.below(2) == 0 {
                n.choose_terminal(&id);
            }
        }
        3 => {
            n.typed(URLS[rng.below(URLS.len())]);
        }
        4 => {
            let r = pick(rng, &rows);
            let to = rng.below(rows.len() + 2);
            n.move_row(&r, to);
        }
        5 => {
            let p = pick(rng, &pages);
            let r = pick(rng, &rows);
            let side = rng.side();
            n.pair(&p, &r, side);
        }
        6 => {
            n.unpair(&pick(rng, &rows));
        }
        _ => {
            n.close(&pick(rng, &pages));
        }
    }
}
```

### The rows survive the file

The file sample, an empty navigator, a single new launcher and a single
terminal chosen from one each come back from the file with identical rows:
ids, folders, sides and pages, in order. Writing what was read gives the
same text again, so a navigator read from the file and not changed is never
found to differ from it. Nothing is selected after reading (D54). This
fails if any field is lost or changed on the way through the file.

```rust
#[test]
fn hand_made_rows_survive_the_file() {
    let mut launcher = Navigator::new();
    launcher.new_launcher();
    let mut terminal = Navigator::new();
    let id = terminal.new_launcher();
    assert!(terminal.choose_terminal(&id));
    for n in [file_sample(), Navigator::new(), launcher, terminal] {
        let again = reload(&n);
        assert_eq!(again.rows(), n.rows());
        assert_eq!(again.selected(), None);
        assert_eq!(again.to_toml(), n.to_toml());
    }
}
```

The launcher is written as the file has always held a page with no address
(D118 adds nothing to the format): a version-2 row whose page is
`kind = "page"` with an empty `url` and `title`, and it reads back as the
launcher. This fails if the launcher gets a kind, key or value of its own
in the file.

```rust
#[test]
fn the_launcher_is_written_as_a_page_with_no_address() {
    let mut n = Navigator::new();
    let id = n.new_launcher();
    let row = n.selected().unwrap().to_string();
    let text = n.to_toml();
    let want = format!(
        "version = 2\n\n[[row]]\nid = \"{row}\"\nfolder = \"\"\n\n[row.left]\nid = \"{id}\"\ntitle = \"\"\nurl = \"\"\nkind = \"page\"\n"
    );
    assert_eq!(text, want);
    assert!(reload(&n).page(&id).unwrap().is_launcher());
}
```

Titles, URLs and folders holding quotes, backslashes, line breaks, TOML
syntax, control characters and bidirectional marks survive too. This fails
if any of that text is written unescaped, so the file reads back otherwise
or not at all.

```rust
#[test]
fn hostile_text_survives_the_file() {
    for t in ["\"quoted\" \\ back", "line\nbreak", "[[row]]", "[row.left]", "nul\u{0}esc\u{1b}", "'''", "\u{202e}rtl", "crlf\r\n", "kind = \"page\""] {
        let mut rows = file_rows();
        rows[1].folder = t.to_string();
        rows[2].folder = t.to_string();
        rows[1].left.title = t.to_string();
        rows[1].right.as_mut().unwrap().url = format!("https://x/{t}");
        rows[3].right.as_mut().unwrap().title = t.to_string();
        let n = Navigator::from_rows(rows);
        assert_eq!(reload(&n).rows(), n.rows(), "{t:?}");
    }
}
```

Every navigator a fixed-seed sequence of random operations passes through,
starting empty and starting from the file sample, survives the file with
identical rows and nothing selected, and writes the same text after
reading. This fails on any reachable navigator that the file doesn't carry
whole, such as one whose ids `from_toml` would refuse.

```rust
#[test]
fn rows_made_by_random_operations_survive_the_file() {
    for (seed, start) in [(0x7e57_f11e_u64, Navigator::new()), (0xf11e_0002, file_sample())] {
        let mut rng = Lcg(seed);
        let mut n = start;
        for step in 1..=2000 {
            random_op(&mut n, &mut rng);
            let again = reload(&n);
            assert_eq!(again.rows(), n.rows(), "step {step}");
            assert_eq!(again.selected(), None, "step {step}");
            assert_eq!(again.to_toml(), n.to_toml(), "step {step}");
        }
    }
}
```

### Nothing else is written

`assert_only_rows` checks that a file's text is version 2, first, and holds
only the keys D44 names: `version` and `row` at the top, `id`, `folder`,
`left` and `right` in a row, and `id`, `title`, `url` and `kind` in a page.
It reads the text as TOML, so it doesn't depend on how the writer lays it
out. The conversion tests below use it.

```rust
fn assert_only_rows(text: &str) {
    assert!(text.starts_with("version = 2\n"), "{text}");
    let file: toml::Table = toml::from_str(text).unwrap();
    let only = |t: &toml::Table, allowed: &[&str], required: &[&str], what: &str| {
        for k in t.keys() {
            assert!(allowed.contains(&k.as_str()), "{what} holds {k:?}:\n{text}");
        }
        for k in required {
            assert!(t.contains_key(*k), "{what} lacks {k:?}:\n{text}");
        }
    };
    only(&file, &["version", "row"], &["version"], "the file");
    assert_eq!(file["version"].as_integer(), Some(2));
    let Some(rows) = file.get("row") else { return };
    for r in rows.as_array().expect("row is an array") {
        let r = r.as_table().expect("a row is a table");
        only(r, &["id", "folder", "left", "right"], &["id", "left"], "a row");
        for side in ["left", "right"] {
            if let Some(p) = r.get(side) {
                only(p.as_table().expect("a page is a table"), &["id", "title", "url", "kind"], &["id", "kind"], "a page");
            }
        }
    }
}
```

### A version-1 file is converted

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

It reads as one row per entry, in order, each entry the row's left page with
nothing on the right, keeping the entry's id, title, URL and kind, and the
entry's folder as the row's. The expected values are written out by hand.
Nothing is selected. This fails if the conversion drops or moves a field, or
the defaults for a missing URL or folder change.

```rust
#[test]
fn a_version_1_file_reads_as_one_row_per_entry() {
    let n = Navigator::from_toml(VERSION_1).unwrap();
    assert_eq!(n.selected(), None);
    let expected = [
        ("e1", "Terminal", "", Kind::Terminal, ""),
        ("e2", "Notes app", "http://localhost:5173/", Kind::Page, "Local"),
        ("e5", "Docs", "https://docs.example/", Kind::Page, ""),
    ];
    assert_eq!(n.rows().len(), expected.len());
    for (r, (id, title, url, kind, folder)) in n.rows().iter().zip(expected) {
        assert_eq!(r.left, Page { id: id.into(), title: title.into(), url: url.into(), kind });
        assert_eq!(r.right, None);
        assert_eq!(r.folder, folder);
    }
}
```

Each converted row gets a fresh id: one the file accepts, unique among the
rows, and not any page's id. A version-1 file with no entries is an empty
navigator. This fails if the rows get their ids before `from_rows` has
counted the page ids.

```rust
#[test]
fn converted_rows_get_fresh_ids() {
    let n = Navigator::from_toml(VERSION_1).unwrap();
    assert_ids_unique(&n);
    let pages: HashSet<String> = all_page_ids(&n).into_iter().collect();
    for r in row_ids(&n) {
        assert!(valid_id(&r), "{r}");
        assert!(!pages.contains(&r), "row id {r} is a page's");
    }
    assert!(Navigator::from_toml("version = 1").unwrap().rows().is_empty());
}
```

Saving a converted file writes version 2, which reads back to the same rows,
row ids included, and writes the same text again. This fails if a converted
navigator is written in any other form.

```rust
#[test]
fn a_converted_file_is_saved_as_version_2() {
    let n = Navigator::from_toml(VERSION_1).unwrap();
    let text = n.to_toml();
    assert_only_rows(&text);
    let again = Navigator::from_toml(&text).unwrap();
    assert_eq!(again.rows(), n.rows());
    assert_eq!(again.to_toml(), text);
}
```

### A damaged file is reported

`page_toml` and `row_toml` write a page's table and a row's header, the
pieces the files below are built from.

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

It reads to the rows it describes, and so does a file built from the pieces
above, so each damaged variant below differs from a good file only by its
damage. This fails if the format drifts from D44's shape, and it is the
positive control for the next test.

```rust
#[test]
fn a_hand_written_version_2_file_reads() {
    let n = Navigator::from_toml(VERSION_2).unwrap();
    assert_eq!(n.selected(), None);
    let p = |id: &str, title: &str, url: &str, kind| Page { id: id.into(), title: title.into(), url: url.into(), kind };
    assert_eq!(
        n.rows(),
        [
            row("e1", "", p("e2", "Terminal", "", Kind::Terminal), None),
            row(
                "e3",
                "Local",
                p("e4", "Notes app", "http://localhost:5173/", Kind::Page),
                Some(p("e5", "Docs", "https://docs.example/", Kind::Page))
            ),
        ]
    );
    let built = format!("version = 2\n{}{}", row_toml("e1"), page_toml("row.left", "e2", "page"));
    assert_eq!(Navigator::from_toml(&built).unwrap().rows().len(), 1);
    assert!(Navigator::from_toml("version = 2").unwrap().rows().is_empty());
}
```

Each of these is reported as damaged, with a reason: text that isn't TOML;
an unknown, missing or mistyped version; an unknown key at the top, in a row
or in a page, the selection, focus and divider among them; a bad kind; a
repeated page or row id; an id `valid_id` refuses, for a row or a page; a
row with a right page and no left, or with none; a third page, as another
key or as a list of pages; a page that isn't a table; and version-1 text
that is itself damaged or holds rows. The "left as a list" case writes
`[[row.left]]` twice, an array of two pages where one table is expected; it
is valid TOML, so only the format refuses it. This fails if any of these is
read as rows, or refused with no reason.

```rust
#[test]
fn damaged_files_are_reported() {
    let v2 = |body: String| format!("version = 2\n{body}");
    let one = |row: &str, left: &str, kind: &str| format!("{}{}", row_toml(row), page_toml("row.left", left, kind));
    let pair = |row: &str, left: &str, right: &str| format!("{}{}", one(row, left, "page"), page_toml("row.right", right, "page"));
    let mut cases: Vec<(&str, String)> = vec![
        ("not TOML", "not toml at all [".into()),
        ("broken table", v2("[[row]\nid = \"e1\"\n".into())),
        ("empty text", String::new()),
        ("version 3", v2(String::new()).replace("version = 2", "version = 3")),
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
    ];
    for bad in ["r1", "p1", "../x", "e01", "e0", "e", "", "e1/", "E1", "e1234567890", " e1"] {
        cases.push(("bad row id", v2(one(bad, "e2", "page"))));
        cases.push(("bad left id", v2(one("e1", bad, "page"))));
        cases.push(("bad right id", v2(pair("e1", "e2", bad))));
    }
    for (what, text) in cases {
        match Navigator::from_toml(&text) {
            Err(Damaged(why)) => assert!(!why.is_empty(), "{what}: no reason given"),
            Ok(n) => panic!("{what} was read as {:?} from\n{text}", n.rows()),
        }
    }
}
```

### Ids made after loading are new

New, a typed URL with nothing selected, and unpairing, repeated, never give
an id the file held, for a page or a row, nor one given before. This holds
for the file sample, whose highest id is a row's, for a converted version-1
file, and for a file whose ids are sparse and large. This fails if `next` is
set from some of the ids only, such as the pages'.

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
    for text in [file_sample().to_toml(), VERSION_1.to_string(), sparse] {
        let mut n = Navigator::from_toml(&text).unwrap();
        let mut seen = all_ids(&n);
        let loaded = seen.clone();
        let fresh = |n: &Navigator, id: String, seen: &mut HashSet<String>| {
            assert!(!loaded.contains(&id), "{id} was in the file");
            assert!(seen.insert(id.clone()), "{id} was given before");
            assert!(valid_id(&id), "{id}");
            assert_ids_unique(n);
        };
        for _ in 0..10 {
            let id = n.new_launcher();
            fresh(&n, id, &mut seen);
            let r = n.selected().unwrap().to_string();
            fresh(&n, r, &mut seen);
            let focused = n.focused_page().unwrap().id.clone();
            assert!(n.close(&focused));
            let page = n.typed("https://e.example/");
            fresh(&n, page, &mut seen);
            let r = n.selected().unwrap().to_string();
            fresh(&n, r, &mut seen);
        }
        let pairs: Vec<String> = n.rows().iter().filter(|r| r.right.is_some()).map(|r| r.id.clone()).collect();
        for r in pairs {
            let before: HashSet<String> = row_ids(&n).into_iter().collect();
            assert!(n.unpair(&r));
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
is damaged, wherever its highest id is, in version 2 and version 1. That is
a file holding `e999999999` (the next id is `e1000000000`) or `e999999998`
(the next row's own id would be `e1000000000`). This fails if `continues`
checks only the next id rather than the next two, or isn't applied to one
of the versions.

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
    ];
    for (what, text) in cases {
        match Navigator::from_toml(&text) {
            Err(Damaged(why)) => assert!(!why.is_empty(), "{what}: no reason given"),
            Ok(n) => panic!("{what}: a file holding e999999999 was read as {:?}", n.rows()),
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
        assert!(saved.starts_with("version = 2"), "the navigator saves:\n{saved}");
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

### The file changes exactly when the rows do

Main writes the file only when `to_toml` gives text other than what the
file holds, so the text must change exactly when the rows do. Selecting,
clicking, and every refused operation leave the text as it was. This fails
if any of them changes the rows, or the text depends on more than the rows.

```rust
#[test]
fn selecting_and_clicking_change_nothing_written() {
    let mut n = Navigator::from_toml(VERSION_2).unwrap();
    let text = n.to_toml();
    for r in ["e1", "e3", "e9"] {
        n.select(r);
        n.click(Side::Right);
        n.click(Side::Left);
        assert!(!n.pair("e2", "e3", Side::Right), "into a full row");
        assert!(!n.unpair("e1"), "a single row");
        assert!(!n.close("e9") && !n.move_row("e9", 0) && !n.pair("e2", "e2", Side::Left));
        assert_eq!(n.to_toml(), text, "with {r} selected");
    }
}
```

Every structural operation that succeeds changes the text: New, a typed
URL over a page, over a terminal and with nothing selected, a move to
another place, pairing on either side, unpairing, and closing either a
single row's page or one half of a pair. Each starts from the file sample,
read from its file. Pairing is within the `Local` folder, from the pair
`e3` into the single row `e6`. This fails if a change to the rows isn't
written, so main would never save it.

```rust
#[test]
fn every_change_to_the_rows_changes_what_is_written() {
    let fresh = || Navigator::from_toml(&file_sample().to_toml()).unwrap();
    let text = fresh().to_toml();
    type Change = fn(&mut Navigator) -> bool;
    let cases: [(&str, Change); 10] = [
        ("new", |n| !n.new_launcher().is_empty()),
        ("typed, nothing selected", |n| !n.typed("https://t.example/").is_empty()),
        ("typed over a page", |n| n.select("e6") && !n.typed("https://t.example/").is_empty()),
        ("typed over a terminal", |n| n.select("e1") && !n.typed("https://t.example/").is_empty()),
        ("move", |n| n.move_row("e1", 1)),
        ("pair left", |n| n.pair("e4", "e6", Side::Left)),
        ("pair right", |n| n.pair("e5", "e6", Side::Right)),
        ("unpair", |n| n.unpair("e3")),
        ("close a single row", |n| n.close("e2")),
        ("close half a pair", |n| n.close("e5")),
    ];
    for (what, op) in cases {
        let mut n = fresh();
        let before = n.rows().to_vec();
        assert!(op(&mut n), "{what} was refused");
        assert_ne!(n.rows(), before.as_slice(), "{what} changed no row");
        assert_ne!(n.to_toml(), text, "{what} changed the rows but not the text");
    }
}
```

Over a fixed-seed sequence of random operations, the text changes after an
operation exactly when the rows do. A move to the place a row already has,
or a URL typed over a page that already has it and no title, succeeds and
changes no row, so it changes no text either. The sequence is checked to
reach both outcomes often. This fails on any operation whose effect on the
rows and on the text disagree.

```rust
#[test]
fn the_text_changes_exactly_when_the_rows_do() {
    let mut rng = Lcg(0x5a7e_0b1e);
    let mut n = file_sample();
    let mut changed = 0;
    for step in 1..=3000 {
        let (rows, text) = (n.rows().to_vec(), n.to_toml());
        random_op(&mut n, &mut rng);
        let rows_changed = n.rows() != rows.as_slice();
        assert_eq!(n.to_toml() != text, rows_changed, "step {step}: rows changed {rows_changed}");
        changed += usize::from(rows_changed);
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
    let dir = std::env::temp_dir().join(format!("ub-navigator-file-{tag}-{}", std::process::id()));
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
    let (mut file, rows, aside) = NavigatorFile::read(&dir);
    assert!(aside.is_none() && rows.rows().is_empty());
    let n = file_sample();
    assert!(matches!(file.save(&n), Saved::Written));
    assert_eq!(nav_text(&dir).unwrap(), n.to_toml());
    assert!(matches!(file.save(&n), Saved::Unchanged));

    let (mut file, rows, aside) = NavigatorFile::read(&dir);
    assert!(aside.is_none());
    assert_eq!(rows.rows(), n.rows());
    assert!(matches!(file.save(&rows), Saved::Unchanged));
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
    let (mut file, rows, aside) = NavigatorFile::read(&dir);
    let aside = aside.expect("set aside");
    assert!(rows.rows().is_empty() && aside.saving);
    assert!(aside.kept.is_dir() && !dir.join("navigator.toml").exists());
    assert!(aside.notice.contains(aside.kept.file_name().unwrap().to_str().unwrap()), "{}", aside.notice);
    assert!(matches!(file.save(&file_sample()), Saved::Written));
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
    let (mut file, _, aside) = NavigatorFile::read(&dir);
    let aside = aside.expect("set aside");
    assert!(!aside.saving && aside.notice.contains("moved aside"), "{}", aside.notice);
    std::fs::remove_file(&dir).unwrap();
    std::fs::create_dir(&dir).unwrap();
    assert!(matches!(file.save(&file_sample()), Saved::Unchanged));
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
    let (mut file, _, aside) = NavigatorFile::read(&dir);
    assert!(aside.is_none());
    std::fs::write(&dir, "").unwrap();
    let n = file_sample();
    assert!(matches!(file.save(&n), Saved::Failed { notice: Some(_), .. }), "the first failure");
    assert!(matches!(file.save(&n), Saved::Failed { notice: None, .. }), "reported once");
    std::fs::remove_file(&dir).unwrap();
    assert!(matches!(file.save(&n), Saved::Written));
    assert_eq!(nav_text(&dir).unwrap(), n.to_toml());
    std::fs::remove_dir_all(&base).unwrap();
}
```

## Trust

These tests check the trust store (D106): which sites the user has moved
from level 3 (untrusted, the default) to level 2 (trusted), kept by origin
and saved in its own file, `trust.toml`, beside `navigator.toml`. They are
written before the code (M4, T9), against the shape D111 sets:

- `Trust` is the set of trusted origins. `Trust::new()` trusts nothing.
  `Trust::origin_of(url)` is the origin a page's URL is trusted by: its
  scheme, host and port, in the URL standard's ASCII serialisation
  (`Url::origin().ascii_serialization()`: lower case, the host in
  punycode, a default port left out), for `http` and `https` URLs only;
  `None` for anything else (`file:`, `about:`, `data:`, text that isn't a
  URL), which then has no toggle. `is_trusted(url)` says whether a URL's
  origin is trusted. `toggle(url)` moves the URL's origin from untrusted to
  trusted or back and returns the new state, or `None`, changing nothing,
  for a URL with no origin.
- The file: `version = 1`, then `trusted`, a list of origins as strings,
  each as `origin_of` writes it; `trusted` may be left out, and is then
  empty. `to_toml` writes it; the text depends only on which origins are
  trusted, not on the order they were toggled in. `from_toml` reads it.
  An entry that is an origin written another way (capitals, a trailing
  `/`, the scheme's default port, a Unicode host) or repeated is tidied
  quietly into the standard form: read as that origin, not damaged, and
  written tidy by the next save (D111). Refused as `Damaged`: text that
  isn't TOML, another version, an unknown key, an entry that isn't a
  string, and an entry that isn't an origin at all: not `http` or `https`,
  not a URL, or a URL with more than an origin (a path other than `/`, a
  query, a fragment, a user name or password).
- `TrustFile` reads and saves the file as `NavigatorFile` does the
  navigator's (D31): `read(dir)` gives the file, the trust, and a
  `SetAside` when a damaged file was renamed `trust.toml.damaged-<stamp>`
  beside the new one; reading alone writes nothing, an untidy file
  included. `save(&trust)` gives `Saved`, and writes only when the text
  changed. Whether a save of an unchanged trust rewrites an untidy file is
  left open; a save after a change writes the whole file tidy.
- The bar's toggle message is `{"type":"toggle-trust"}`, with no fields:
  the bar never names the origin; Rust toggles the focused page's.
- The shield never hides (D121): with nothing to trust, the bar's state has
  `trusted` `None`, and the shield is greyed out and can't be clicked.
- A click just after a change can't trust (D130). `TrustHold` is when what
  the address field shows last changed, as the bar drew it, by the
  browser's one clock (`Clock`, `Moment`; D138). `sent(&state)` is told each
  state sent to the bar and gives it its number; `shown(seq, now)` is the
  bar confirming it has applied the state of that number (and so every one
  before it); `forget()` is the bar's page starting again (`ready`), after
  which the next state is a change. A change starts the hold only when the
  bar confirms it, and until it does no click may trust. `may_trust(now)`
  says whether a click arriving then may trust: only `TRUST_HOLD_MS` (500)
  or more after the last confirmed change, with no change waiting. Only
  changes the user didn't make there count (D140's spirit): what the field
  shows (the address, and whether it is a terminal, the empty view or an
  empty page) and a notice appearing, the same notice again included. The
  user's own editing of the field, and a notice the user's action hides,
  are not told at all. `shown_url()` is the address the bar last confirmed,
  the only one a click may toggle. Untrusting is never held; that is
  main's to apply, and the integration scenario `trust-hold` checks it.
- `Clock` is the one place the shipped browser reads a clock
  (`tests/no_timers.rs`): `Clock::now()` is a `Moment` on the steady
  clock; `Moment::millis_since` compares two, counting a later one as none;
  `Moment::plus_millis` makes one later, for the tests and the clock hook;
  `Clock::unix_nanos()` and `Clock::unix_secs()` are wall-clock stamps.

The integration scenarios `trust-focus`, `trust-relaunch`,
`trust-damaged` and `trust-hold` check the same through main.

### Fixtures

The URLs the tests trust: a public site with a path, query and fragment, a
local app on a port, and the same local app by its address.

```rust
const SITE: &str = "https://site.example/a/b?c=d#e";
```

```rust
const LOCAL_APP: &str = "http://localhost:5173/app";
```

```rust
const LOCAL_IP: &str = "http://127.0.0.1:5173/app";
```

`trusted_list` is what a trust file's text holds: its version and its
`trusted` origins, sorted, read with the TOML parser itself rather than
`from_toml`, so a test can check what was written without trusting the
reader under test.

```rust
fn trusted_list(text: &str) -> (i64, Vec<String>) {
    let table: toml::Table = toml::from_str(text).unwrap_or_else(|e| panic!("{e} in\n{text}"));
    let version = table.get("version").and_then(toml::Value::as_integer).expect("a version");
    let mut origins: Vec<String> = match table.get("trusted") {
        None => Vec::new(),
        Some(v) => v.as_array().expect("trusted is a list").iter().map(|o| o.as_str().expect("an origin").to_string()).collect(),
    };
    origins.sort();
    (version, origins)
}
```

### Nothing is trusted unless the user puts it there

A new store trusts nothing: not a public site, and not a local app, by
name or address, plain HTTP or not (D106: local apps are level 3 by
default). This fails if anything is trusted by default.

```rust
#[test]
fn nothing_is_trusted_by_default() {
    let t = Trust::new();
    for url in [SITE, LOCAL_APP, LOCAL_IP, "http://[::1]:8080/", "https://localhost/", "http://192.168.1.2/", "file:///tmp/a.html"] {
        assert!(!t.is_trusted(url), "{url}");
    }
    assert_eq!(trusted_list(&t.to_toml()), (1, vec![]));
}
```

### Trust is by origin

A URL's origin is its scheme, host and port, written as the URL standard
writes it: no path, query, fragment or user name; lower case; the host in
punycode; the scheme's default port left out. This fails if the key keeps
more than the origin, or two spellings of one origin give two keys.

```rust
#[test]
fn the_origin_is_scheme_host_and_port() {
    let cases = [
        (SITE, "https://site.example"),
        ("https://site.example", "https://site.example"),
        ("https://site.example:443/", "https://site.example"),
        ("HTTPS://Site.EXAMPLE/x", "https://site.example"),
        ("https://user:secret@site.example/", "https://site.example"),
        ("https://site.example:8443/", "https://site.example:8443"),
        ("http://site.example/", "http://site.example"),
        ("http://site.example:80/", "http://site.example"),
        ("https://bücher.example/", "https://xn--bcher-kva.example"),
        (LOCAL_APP, "http://localhost:5173"),
        (LOCAL_IP, "http://127.0.0.1:5173"),
        ("http://[::1]:8080/", "http://[::1]:8080"),
    ];
    for (url, origin) in cases {
        assert_eq!(Trust::origin_of(url).as_deref(), Some(origin), "{url}");
    }
}
```

A page with no origin to trust has no key, so it gets no toggle: a local
file, a blank or data page, a script URL, nothing, and text that isn't a
URL. This fails if any of them can be trusted.

```rust
#[test]
fn a_url_without_an_origin_has_none() {
    for url in ["", "about:blank", "file:///tmp/a.html", "data:text/html,hi", "javascript:alert(1)", "not a url", "site.example"] {
        assert_eq!(Trust::origin_of(url), None, "{url}");
    }
}
```

Toggling trusts the URL's whole origin, so another page of the same site
is trusted too, and nothing else is: not the same host on another port or
scheme, not a subdomain, not the parent domain. Toggling again, from any
page of the site, untrusts it. Each toggle returns the new state. This
fails if trust is kept by URL, by host alone, or by domain.

```rust
#[test]
fn toggling_trusts_and_untrusts_the_whole_origin() {
    let mut t = Trust::new();
    assert_eq!(t.toggle(SITE), Some(true));
    assert!(t.is_trusted(SITE) && t.is_trusted("https://site.example/other") && t.is_trusted("https://SITE.example:443/"));
    for other in ["http://site.example/", "https://site.example:8443/", "https://www.site.example/", "https://example/", "https://other.example/"] {
        assert!(!t.is_trusted(other), "{other}");
    }
    assert_eq!(t.toggle("https://site.example/other?x"), Some(false));
    assert!(!t.is_trusted(SITE));
    assert_eq!(trusted_list(&t.to_toml()), (1, vec![]));
}
```

A local app is trusted only when the user toggles it, and then only on its
own origin: by name and by address are two origins. This fails if trusting
one trusts the other, or local apps share one key.

```rust
#[test]
fn a_local_app_is_trusted_only_on_its_own_origin() {
    let mut t = Trust::new();
    assert_eq!(t.toggle(LOCAL_APP), Some(true));
    assert!(t.is_trusted("http://localhost:5173/other"));
    assert!(!t.is_trusted(LOCAL_IP) && !t.is_trusted("http://localhost:3000/") && !t.is_trusted("https://localhost:5173/"));
}
```

A toggle of a URL with no origin changes nothing and says so. This fails
if a page with no toggle can still change what is trusted.

```rust
#[test]
fn a_toggle_without_an_origin_changes_nothing() {
    let mut t = Trust::new();
    t.toggle(SITE);
    let text = t.to_toml();
    for url in ["", "about:blank", "file:///tmp/a.html", "not a url"] {
        assert_eq!(t.toggle(url), None, "{url}");
        assert_eq!(t.to_toml(), text, "{url}");
    }
}
```

### The file

What is written is the version and the trusted origins, each as
`origin_of` writes it, and it reads back to the same trust. This fails if
the file holds URLs rather than origins, or drops or adds one.

```rust
#[test]
fn the_trusted_origins_survive_the_file() {
    let mut t = Trust::new();
    for url in [SITE, LOCAL_APP, "https://site.example:8443/x"] {
        t.toggle(url);
    }
    let text = t.to_toml();
    let want = vec!["http://localhost:5173".to_string(), "https://site.example".into(), "https://site.example:8443".into()];
    assert_eq!(trusted_list(&text), (1, want));
    let again = Trust::from_toml(&text).unwrap_or_else(|e| panic!("{e:?} reading\n{text}"));
    assert!(again.is_trusted(SITE) && again.is_trusted(LOCAL_APP) && again.is_trusted("https://site.example:8443/"));
    assert!(!again.is_trusted(LOCAL_IP));
    assert_eq!(again.to_toml(), text);
}
```

The text depends only on which origins are trusted: toggled in another
order, or trusted, untrusted and trusted again, it is the same. Main saves
when the text changes, so this is what keeps an unchanged trust from being
rewritten. This fails if the order of toggles reaches the file.

```rust
#[test]
fn the_text_depends_only_on_what_is_trusted() {
    let mut a = Trust::new();
    for url in [SITE, LOCAL_APP, LOCAL_IP] {
        a.toggle(url);
    }
    let mut b = Trust::new();
    for url in [LOCAL_IP, SITE, LOCAL_APP, SITE, SITE] {
        b.toggle(url);
    }
    assert_eq!(a.to_toml(), b.to_toml());
    assert_ne!(a.to_toml(), Trust::new().to_toml());
}
```

A file written by hand in the proposed shape reads: two origins, and a
file of only the version, which trusts nothing. This fails if the format
drifts from the shape above, and is the positive control for the next
test.

```rust
#[test]
fn a_hand_written_trust_file_reads() {
    let t = Trust::from_toml("version = 1\ntrusted = [\"https://site.example\", \"http://localhost:5173\"]\n").unwrap();
    assert!(t.is_trusted(SITE) && t.is_trusted(LOCAL_APP) && !t.is_trusted(LOCAL_IP));
    let t = Trust::from_toml("version = 1\n").unwrap();
    assert!(!t.is_trusted(SITE));
    let t = Trust::from_toml("version = 1\ntrusted = []\n").unwrap();
    assert!(!t.is_trusted(SITE));
}
```

Each of these is reported as damaged, with a reason: text that isn't TOML;
no, an unknown or a mistyped version; an unknown key; `trusted` that isn't
a list, or holds something other than strings, or tables; and an entry
that isn't an origin at all (D111): a path other than `/`, a query, a
fragment, a user name or password, no scheme, a scheme other than `http`
and `https`, an opaque origin, an empty string, text that isn't a URL. A
damaged file is set aside whole, as D31 does, rather than half read. An
origin written another way is not damaged; that is the next test's. This
fails if any of these is read as trust, or refused with no reason.

```rust
#[test]
fn damaged_trust_files_are_reported() {
    let list = |entries: &str| format!("version = 1\ntrusted = [{entries}]\n");
    let cases: Vec<(&str, String)> = vec![
        ("not TOML", "not toml at all [".into()),
        ("empty text", String::new()),
        ("no version", "trusted = [\"https://site.example\"]\n".into()),
        ("version 0", list("").replace("version = 1", "version = 0")),
        ("version 2", list("").replace("version = 1", "version = 2")),
        ("version -1", list("").replace("version = 1", "version = -1")),
        ("version as text", list("").replace("version = 1", "version = \"1\"")),
        ("unknown key", format!("{}surprise = 1\n", list(""))),
        ("a navigator's rows", format!("{}[[row]]\nid = \"e1\"\n", list(""))),
        ("trusted as text", "version = 1\ntrusted = \"https://site.example\"\n".into()),
        ("an entry as a number", list("1")),
        ("an entry as a table", "version = 1\n[[trusted]]\norigin = \"https://site.example\"\n".into()),
        ("a path", list("\"https://site.example/a\"")),
        ("a user name", list("\"https://user@site.example\"")),
        ("a password", list("\"https://user:pw@site.example\"")),
        ("a path and a slash", list("\"https://site.example/a/\"")),
        ("a query", list("\"https://site.example/?q=1\"")),
        ("an empty query", list("\"https://site.example?\"")),
        ("a fragment", list("\"https://site.example/#top\"")),
        ("a path on a local app", list("\"http://localhost:5173/app\"")),
        ("not a URL", list("\"https://\"")),
        ("a data URL", list("\"data:text/html,hi\"")),
        ("no scheme", list("\"site.example\"")),
        ("a file URL", list("\"file:///tmp\"")),
        ("a blank page", list("\"about:blank\"")),
        ("an opaque origin", list("\"null\"")),
        ("an empty entry", list("\"\"")),
    ];
    for (what, text) in cases {
        match Trust::from_toml(&text) {
            Err(Damaged(why)) => assert!(!why.is_empty(), "{what}: no reason given"),
            Ok(t) => panic!("{what} was read as trust (site trusted: {}) from\n{text}", t.is_trusted(SITE)),
        }
    }
}
```

### An origin written another way is tidied quietly (D111)

Each of these entries is an origin written another way, and reads as that
origin, with no damage: capitals in the scheme or the host, a trailing
`/`, the scheme's default port, both together, and a Unicode host, which
is read as its punycode. A repeated origin, written the same way or
another way, is one origin. What `to_toml` then writes is the standard
form only. This fails if any of them is refused as damaged, read as an
origin other than its own, or written back as it was.

```rust
#[test]
fn an_origin_written_another_way_is_tidied() {
    let cases = [
        ("\"HTTPS://Site.EXAMPLE\"", "https://site.example"),
        ("\"https://site.example/\"", "https://site.example"),
        ("\"https://site.example:443\"", "https://site.example"),
        ("\"http://site.example:80/\"", "http://site.example"),
        ("\"https://Site.example:443/\"", "https://site.example"),
        ("\"https://site.example:8443/\"", "https://site.example:8443"),
        ("\"http://LOCALHOST:5173/\"", "http://localhost:5173"),
        ("\"https://bücher.example\"", "https://xn--bcher-kva.example"),
        ("\"https://site.example\", \"https://site.example\"", "https://site.example"),
        ("\"https://site.example\", \"HTTPS://site.example:443/\"", "https://site.example"),
    ];
    for (entries, origin) in cases {
        let text = format!("version = 1\ntrusted = [{entries}]\n");
        let t = Trust::from_toml(&text).unwrap_or_else(|e| panic!("{entries} refused as {e:?}"));
        assert!(t.is_trusted(&format!("{origin}/any/page")), "{entries} is not read as {origin}");
        assert_eq!(trusted_list(&t.to_toml()), (1, vec![origin.to_string()]), "{entries}");
    }
}
```

A tidied file keeps the origins written the standard way beside the
others, and trusts nothing it didn't name: the same host on another port
or scheme stays untrusted. This fails if tidying widens what is trusted.

```rust
#[test]
fn tidying_trusts_no_more_than_the_file_names() {
    let t = Trust::from_toml("version = 1\ntrusted = [\"https://Site.example/\", \"http://localhost:5173\"]\n").unwrap();
    assert!(t.is_trusted(SITE) && t.is_trusted(LOCAL_APP));
    for other in ["http://site.example/", "https://site.example:8443/", "https://www.site.example/", LOCAL_IP] {
        assert!(!t.is_trusted(other), "{other}");
    }
    let want = vec!["http://localhost:5173".to_string(), "https://site.example".into()];
    assert_eq!(trusted_list(&t.to_toml()), (1, want));
}
```

Reading an untidy file writes nothing, sets nothing aside and says
nothing; it is the trust it names. The next save, after a toggle, writes
the whole file in the standard form, the untouched entries tidied too.
This fails if reading rewrites the file, an untidy file is set aside, or
a save keeps an entry as it was written.

```rust
#[test]
fn an_untidy_trust_file_is_read_quietly_and_saved_tidy() {
    let dir = folder("trust-untidy");
    let untidy = "version = 1\ntrusted = [\"HTTPS://Site.example:443/\", \"https://site.example\", \"http://LOCALHOST:5173/\"]\n";
    std::fs::write(dir.join("trust.toml"), untidy).unwrap();
    let (mut file, mut trust, aside) = TrustFile::read(&dir);
    assert!(aside.is_none(), "an untidy file is not damaged");
    assert!(kept_aside(&dir).is_empty());
    assert!(trust.is_trusted(SITE) && trust.is_trusted(LOCAL_APP));
    assert_eq!(trust_text(&dir).unwrap(), untidy, "reading alone writes nothing");
    assert_eq!(trust.toggle("https://other.example/"), Some(true));
    assert!(matches!(file.save(&trust), Saved::Written));
    let want = vec!["http://localhost:5173".to_string(), "https://other.example".into(), "https://site.example".into()];
    assert_eq!(trusted_list(&trust_text(&dir).unwrap()), (1, want));
    assert_eq!(trust_text(&dir).unwrap(), trust.to_toml());
    std::fs::remove_dir_all(&dir).unwrap();
}
```

### Reading and saving the trust file

`trust_text` reads the trust file in a folder; the folders are `folder`'s,
above, each test with its own tag.

```rust
fn trust_text(dir: &std::path::Path) -> std::io::Result<String> {
    std::fs::read_to_string(dir.join("trust.toml"))
}
```

`kept_aside` lists the trust files set aside in a folder.

```rust
fn kept_aside(dir: &std::path::Path) -> Vec<std::path::PathBuf> {
    let mut kept: Vec<_> = std::fs::read_dir(dir)
        .unwrap()
        .map(|e| e.unwrap().path())
        .filter(|p| p.file_name().unwrap().to_string_lossy().starts_with("trust.toml.damaged-"))
        .collect();
    kept.sort();
    kept
}
```

No file trusts nothing, with nothing set aside, and reading writes
nothing; the first save of a change writes `trust.toml`, and saving the
same trust again writes nothing. A file that reads is the trust it holds,
and saving that writes nothing either. The navigator's file beside it is
not touched. This fails if a missing file is taken as damaged, the store
writes a file nobody changed, or writes over the navigator's.

```rust
#[test]
fn the_trust_file_is_written_only_when_trust_changes() {
    let dir = folder("trust-none");
    std::fs::write(dir.join("navigator.toml"), "version = 2\n").unwrap();
    let (mut file, trust, aside) = TrustFile::read(&dir);
    assert!(aside.is_none() && !trust.is_trusted(SITE) && !trust.is_trusted(LOCAL_APP));
    assert!(trust_text(&dir).is_err(), "reading writes nothing");
    assert!(matches!(file.save(&trust), Saved::Unchanged), "nothing trusted, nothing to write");
    assert!(trust_text(&dir).is_err(), "an unchanged trust writes nothing");
    let mut t = Trust::new();
    t.toggle(SITE);
    assert!(matches!(file.save(&t), Saved::Written));
    assert_eq!(trust_text(&dir).unwrap(), t.to_toml());
    assert!(matches!(file.save(&t), Saved::Unchanged));

    let (mut file, trust, aside) = TrustFile::read(&dir);
    assert!(aside.is_none() && trust.is_trusted(SITE));
    assert!(matches!(file.save(&trust), Saved::Unchanged));
    t.toggle(SITE);
    assert!(matches!(file.save(&t), Saved::Written), "untrusting is a change too");
    assert_eq!(trusted_list(&trust_text(&dir).unwrap()), (1, vec![]));
    assert_eq!(std::fs::read_to_string(dir.join("navigator.toml")).unwrap(), "version = 2\n");
    std::fs::remove_dir_all(&dir).unwrap();
}
```

A damaged file is set aside, not lost (D31): it is renamed
`trust.toml.damaged-<stamp>` beside the new one, unchanged; nothing is
trusted; the notice names where it was kept; and saving goes on, so the
next toggle writes a new `trust.toml`. The navigator's file beside it is
not touched. This fails if a damaged file is lost, half read, written
over, or set aside under the navigator's name.

```rust
#[test]
fn a_damaged_trust_file_is_set_aside() {
    let dir = folder("trust-damaged");
    let damaged = "version = 1\ntrusted = [\"https://site.example/a\"]\n";
    std::fs::write(dir.join("trust.toml"), damaged).unwrap();
    std::fs::write(dir.join("navigator.toml"), "version = 2\n").unwrap();
    let (mut file, trust, aside) = TrustFile::read(&dir);
    let aside = aside.expect("set aside");
    assert!(!trust.is_trusted(SITE) && aside.saving);
    assert_eq!(kept_aside(&dir), vec![aside.kept.clone()]);
    assert_eq!(std::fs::read_to_string(&aside.kept).unwrap(), damaged, "kept unchanged");
    assert!(!dir.join("trust.toml").exists());
    assert!(aside.notice.contains(aside.kept.file_name().unwrap().to_str().unwrap()), "{}", aside.notice);
    let mut t = Trust::new();
    t.toggle(LOCAL_APP);
    assert!(matches!(file.save(&t), Saved::Written));
    assert_eq!(trusted_list(&trust_text(&dir).unwrap()), (1, vec!["http://localhost:5173".to_string()]));
    assert_eq!(std::fs::read_to_string(dir.join("navigator.toml")).unwrap(), "version = 2\n");
    assert!(!dir.read_dir().unwrap().any(|e| e.unwrap().file_name().to_string_lossy().starts_with("navigator.toml.damaged")));
    std::fs::remove_dir_all(&dir).unwrap();
}
```

A file that can't be read (here a folder in its place) is set aside too.
This fails if a read error other than a missing file is taken as no file.

```rust
#[test]
fn an_unreadable_trust_file_is_set_aside() {
    let dir = folder("trust-unreadable");
    std::fs::create_dir(dir.join("trust.toml")).unwrap();
    let (mut file, trust, aside) = TrustFile::read(&dir);
    let aside = aside.expect("set aside");
    assert!(!trust.is_trusted(SITE) && aside.saving);
    assert!(aside.kept.is_dir() && !dir.join("trust.toml").exists());
    let mut t = Trust::new();
    t.toggle(SITE);
    assert!(matches!(file.save(&t), Saved::Written));
    std::fs::remove_dir_all(&dir).unwrap();
}
```

A file that can't be read and can't be moved aside turns saving off, so it
is never written over. As for the navigator, the data folder is a file,
then replaced by a folder where a save could be written, and none is. This
fails if saving stays on.

```rust
#[test]
fn a_trust_file_that_cannot_be_moved_aside_turns_saving_off() {
    let base = folder("trust-unmovable");
    let dir = base.join("data");
    std::fs::write(&dir, "").unwrap();
    let (mut file, trust, aside) = TrustFile::read(&dir);
    let aside = aside.expect("set aside");
    assert!(!trust.is_trusted(SITE));
    assert!(!aside.saving && aside.notice.contains("moved aside"), "{}", aside.notice);
    std::fs::remove_file(&dir).unwrap();
    std::fs::create_dir(&dir).unwrap();
    let mut t = Trust::new();
    t.toggle(SITE);
    assert!(matches!(file.save(&t), Saved::Unchanged));
    assert!(trust_text(&dir).is_err(), "nothing written");
    std::fs::remove_dir_all(&base).unwrap();
}
```

A save that fails reports the failure, with a notice the first time only,
and keeps the change unsaved, so the next save tries again and writes it.
This fails if a failed write is reported as written, the notice is given
every time or never, or a failure is taken as saved.

```rust
#[test]
fn a_failed_trust_save_is_reported_once_and_tried_again() {
    let base = folder("trust-failing");
    let dir = base.join("data");
    let (mut file, _, aside) = TrustFile::read(&dir);
    assert!(aside.is_none());
    std::fs::write(&dir, "").unwrap();
    let mut t = Trust::new();
    t.toggle(SITE);
    assert!(matches!(file.save(&t), Saved::Failed { notice: Some(_), .. }), "the first failure");
    assert!(matches!(file.save(&t), Saved::Failed { notice: None, .. }), "reported once");
    std::fs::remove_file(&dir).unwrap();
    assert!(matches!(file.save(&t), Saved::Written));
    assert_eq!(trust_text(&dir).unwrap(), t.to_toml());
    std::fs::remove_dir_all(&base).unwrap();
}
```

### The bar's toggle

The bar's shield sends `toggle-trust`, which names nothing: which origin
it toggles is Rust's to say, from the focused page, so the bar can't
trust a site the user isn't looking at. A message naming an origin, a URL
or a state is dropped. This fails if the message takes fields.

```rust
#[test]
fn the_toggle_message_names_no_origin() {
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

### Nothing to trust: a greyed shield (D121)

The bar's state has no trust for a terminal, the empty view or an empty
page, and has it for a web page by its origin: `trusted` is what main
gives in `BarPage`, and `None` there is the greyed shield. This fails if a
page with nothing to trust is given a shield state.

```rust
#[test]
fn nothing_to_trust_is_no_trust_state() {
    assert_eq!(bar_of(Some("r1"), BarPage::default()).trusted, None, "a terminal");
    assert_eq!(bar_of(None, BarPage::default()).trusted, None, "the empty view");
    assert_eq!(bar_of(Some("r4"), BarPage::default()).trusted, None, "an empty page");
    let page = BarPage { url: SITE.into(), trusted: Some(false), ..BarPage::default() };
    assert_eq!(bar_of(Some("r4"), page).trusted, Some(false));
    let page = BarPage { url: SITE.into(), trusted: Some(true), ..BarPage::default() };
    assert_eq!(bar_of(Some("r4"), page).trusted, Some(true));
}
```

### The clock (D138)

A moment later by some milliseconds is that many after it; an earlier
moment is none after. The clock never goes back between two reads. The
wall-clock stamps are after 2020. This fails if `Moment`'s arithmetic is
wrong or a stamp is read from the wrong epoch.

```rust
#[test]
fn moments_compare_by_milliseconds() {
    let t0 = Clock::now();
    assert_eq!(t0.plus_millis(1_234).millis_since(t0), 1_234);
    assert_eq!(t0.millis_since(t0.plus_millis(1_234)), 0, "an earlier moment is none after");
    assert_eq!(t0.millis_since(t0), 0);
    let t1 = Clock::now();
    assert!(t1 >= t0);
    assert!(Clock::unix_secs() > 1_577_836_800.0, "{}", Clock::unix_secs());
    assert!(Clock::unix_nanos() > 1_577_836_800_000_000_000);
}
```

### A click just after a change can't trust (D130)

`field_state` is the bar's state for what `ui` has selected, with the page
as given, sent whether or not it is the same as the last one. `at` is a
moment `ms` milliseconds after `t0`.

```rust
fn field_state(ui: &mut Ui, page: BarPage) -> ChromeState {
    ui.forget_bar();
    ui.bar(page, "").expect("sent")
}
```

```rust
fn at(t0: Moment, ms: u64) -> Moment {
    t0.plus_millis(ms)
}
```

`site` is the bar's page for `url`, untrusted.

```rust
fn site(url: &str) -> BarPage {
    BarPage { url: url.into(), trusted: Some(false), ..BarPage::default() }
}
```

`drawn` sends a state and has the bar confirm it at once, at `ms`.

```rust
fn drawn(hold: &mut TrustHold, state: &ChromeState, t0: Moment, ms: u64) {
    let seq = hold.sent(state);
    hold.shown(seq, at(t0, ms));
}
```

Nothing drawn yet means nothing shown, so nothing can be trusted. A
change starts the hold when the bar confirms it: a click 499 ms after the
confirmation can't trust, one at 500 ms can. This fails if the window is
shorter or longer than 500 ms, or counts from anything but the change the
bar drew.

```rust
#[test]
fn a_click_within_500_ms_of_a_drawn_change_cannot_trust() {
    assert_eq!(TRUST_HOLD_MS, 500);
    let t0 = Clock::now();
    let mut hold = TrustHold::default();
    assert!(!hold.may_trust(at(t0, 10_000)), "nothing shown yet");
    let mut ui = sample_ui();
    assert!(ui.rows.select("r4"));
    drawn(&mut hold, &field_state(&mut ui, site(SITE)), t0, 10_000);
    for ms in [10_000, 10_001, 10_250, 10_499] {
        assert!(!hold.may_trust(at(t0, ms)), "{ms}");
    }
    for ms in [10_500, 10_501, 20_000] {
        assert!(hold.may_trust(at(t0, ms)), "{ms}");
    }
}
```

Until the bar confirms a change, no click may trust, however long it
takes; the hold then runs from the confirmation. States are numbered in
the order sent, and a confirmation is of that state and every one before
it, since the bar applies them in order: an older one settles nothing
newer, and a newer one, even of a state that changed nothing, settles the
change before it. This fails if the hold starts when Rust sends a change
rather than when the bar has drawn it.

```rust
#[test]
fn until_the_bar_confirms_a_change_no_click_trusts() {
    let t0 = Clock::now();
    let mut ui = sample_ui();
    assert!(ui.rows.select("r4"));
    let mut hold = TrustHold::default();
    drawn(&mut hold, &field_state(&mut ui, site(SITE)), t0, 0);
    assert!(hold.may_trust(at(t0, 1_000)));
    let first = hold.sent(&field_state(&mut ui, site("https://other.example/")));
    for ms in [1_000, 5_000, 60_000] {
        assert!(!hold.may_trust(at(t0, ms)), "unconfirmed at {ms}");
    }
    hold.shown(first - 1, at(t0, 60_000));
    assert!(!hold.may_trust(at(t0, 61_000)), "an older confirmation settles nothing newer");
    hold.shown(first, at(t0, 61_000));
    assert!(!hold.may_trust(at(t0, 61_499)));
    assert!(hold.may_trust(at(t0, 61_500)));
    let change = hold.sent(&field_state(&mut ui, site("https://third.example/")));
    let after = hold.sent(&field_state(&mut ui, BarPage { loading: true, ..site("https://third.example/") }));
    assert!(after > change, "numbered in order");
    hold.shown(after, at(t0, 70_000));
    assert!(!hold.may_trust(at(t0, 70_499)));
    assert!(hold.may_trust(at(t0, 70_500)), "a later confirmation settles the change before it");
}
```

Each change of the address starts the window again: a page changing its
own address every 400 ms (`history.pushState`) can never be trusted. The
same address sent again, or a change to the rest of the state only
(loading, back and forward, the shield itself), is not a change. This
fails if a page can keep its shield clickable by changing its address, or
if a state that leaves the field as it was holds the shield back.

```rust
#[test]
fn only_a_change_to_the_address_field_starts_the_window() {
    let t0 = Clock::now();
    let mut ui = sample_ui();
    assert!(ui.rows.select("r4"));
    let mut hold = TrustHold::default();
    drawn(&mut hold, &field_state(&mut ui, site(SITE)), t0, 0);
    for n in 1..20u64 {
        assert!(!hold.may_trust(at(t0, n * 400)), "before change {n}");
        drawn(&mut hold, &field_state(&mut ui, site(&format!("https://site.example/push?{n}"))), t0, n * 400);
        assert!(!hold.may_trust(at(t0, n * 400 + 399)), "after change {n}");
    }
    let mut hold = TrustHold::default();
    drawn(&mut hold, &field_state(&mut ui, site(SITE)), t0, 0);
    let others = [
        BarPage { loading: true, ..site(SITE) },
        BarPage { can_go_back: true, can_go_forward: true, ..site(SITE) },
        BarPage { trusted: Some(true), ..site(SITE) },
        site(SITE),
    ];
    for (i, p) in others.into_iter().enumerate() {
        drawn(&mut hold, &field_state(&mut ui, p), t0, 300 + i as u64);
    }
    assert!(hold.may_trust(at(t0, 500)), "the field never changed after 0");
}
```

The field is also whether it shows a terminal, the empty view or an empty
page: moving between them, or from one of them to a page, is a change.
This fails if switching to a page from a terminal or the empty view leaves
the shield clickable at once.

```rust
#[test]
fn switching_what_the_field_shows_is_a_change() {
    let t0 = Clock::now();
    let mut hold = TrustHold::default();
    let mut ui = sample_ui();
    let steps: [(Option<&str>, BarPage); 4] =
        [(None, BarPage::default()), (Some("r1"), BarPage::default()), (Some("r4"), BarPage::default()), (Some("r4"), site(SITE))];
    for (i, (row, page)) in steps.into_iter().enumerate() {
        match row {
            Some(r) => assert!(ui.rows.select(r)),
            None => assert!(ui.rows.selected().is_none()),
        }
        let ms = 1_000 * (i as u64 + 1);
        drawn(&mut hold, &field_state(&mut ui, page), t0, ms);
        assert!(!hold.may_trust(at(t0, ms + 499)), "step {i}");
        assert!(hold.may_trust(at(t0, ms + 500)), "step {i}");
    }
}
```

A notice appearing is a change: a state sent with one, and the same notice
sent again, which the bar shows afresh. A state with no notice is not.
This fails if a notice appearing leaves the shield clickable at once.

```rust
#[test]
fn a_notice_appearing_is_a_change() {
    let t0 = Clock::now();
    let mut ui = sample_ui();
    assert!(ui.rows.select("r4"));
    let mut hold = TrustHold::default();
    drawn(&mut hold, &field_state(&mut ui, site(SITE)), t0, 0);
    for n in 1..4u64 {
        let ms = n * 1_000;
        let s = ui.bar(site(SITE), "Refused: a typed address can't run a script").expect("a notice is always sent");
        drawn(&mut hold, &s, t0, ms);
        assert!(!hold.may_trust(at(t0, ms + 499)), "notice {n}");
        assert!(hold.may_trust(at(t0, ms + 500)), "notice {n}");
    }
    drawn(&mut hold, &field_state(&mut ui, site(SITE)), t0, 5_000);
    assert!(hold.may_trust(at(t0, 5_000)), "no notice is no change");
}
```

The bar's page starting again (`forget`) leaves nothing shown: no click
may trust until a state is drawn, and that state is a change, even if it
is the same as before. This fails if a reloaded bar's first state lets a
click through at once.

```rust
#[test]
fn a_bar_that_starts_again_shows_a_change() {
    let t0 = Clock::now();
    let mut ui = sample_ui();
    assert!(ui.rows.select("r4"));
    let mut hold = TrustHold::default();
    drawn(&mut hold, &field_state(&mut ui, site(SITE)), t0, 0);
    assert!(hold.may_trust(at(t0, 1_000)));
    hold.forget();
    assert!(!hold.may_trust(at(t0, 2_000)));
    assert_eq!(hold.shown_url(), None);
    drawn(&mut hold, &field_state(&mut ui, site(SITE)), t0, 2_000);
    assert!(!hold.may_trust(at(t0, 2_499)));
    assert!(hold.may_trust(at(t0, 2_500)));
}
```

The address a click may toggle is the one the bar last confirmed: never
one sent but not yet drawn, and none for a terminal or the empty view.
This fails if the toggle can reach an address the bar hasn't shown.

```rust
#[test]
fn a_click_toggles_the_address_last_drawn() {
    let t0 = Clock::now();
    let mut ui = sample_ui();
    let mut hold = TrustHold::default();
    assert_eq!(hold.shown_url(), None, "nothing drawn");
    drawn(&mut hold, &field_state(&mut ui, BarPage::default()), t0, 0);
    assert_eq!(hold.shown_url(), None, "the empty view");
    assert!(ui.rows.select("r1"));
    drawn(&mut hold, &field_state(&mut ui, BarPage::default()), t0, 0);
    assert_eq!(hold.shown_url(), None, "a terminal");
    assert!(ui.rows.select("r4"));
    drawn(&mut hold, &field_state(&mut ui, site(SITE)), t0, 0);
    assert_eq!(hold.shown_url(), Some(SITE));
    let next = hold.sent(&field_state(&mut ui, site("https://other.example/")));
    assert_eq!(hold.shown_url(), Some(SITE), "sent, not yet drawn");
    hold.shown(next, at(t0, 10));
    assert_eq!(hold.shown_url(), Some("https://other.example/"));
}
```

A moment earlier than the confirmed change (a click whose moment was read
before it) holds the shield rather than letting the click through. This
fails if a moment before the change opens the window.

```rust
#[test]
fn a_moment_before_the_change_holds_the_shield() {
    let t0 = Clock::now();
    let mut ui = sample_ui();
    assert!(ui.rows.select("r4"));
    let mut hold = TrustHold::default();
    drawn(&mut hold, &field_state(&mut ui, site(SITE)), t0, 50_000);
    assert!(!hold.may_trust(at(t0, 1_000)));
    assert!(!hold.may_trust(t0));
}
```

The bar confirms each state it has applied with `shown`, carrying the
state's number and nothing else: no site, no text. `field-changed`, which
reported the user's own editing, is gone: the user's own actions don't
hold the shield. This fails if `shown` takes other fields, or the old
message is still read.

```rust
#[test]
fn the_shown_message_carries_only_a_number() {
    assert_eq!(parse(r#"{"type":"shown","seq":7}"#), Some(ChromeMessage::Shown { seq: 7 }));
    for raw in [
        r#"{"type":"shown"}"#,
        r#"{"type":"shown","seq":-1}"#,
        r#"{"type":"shown","seq":"7"}"#,
        r#"{"type":"shown","seq":7,"url":"https://evil.example/"}"#,
        r#"{"type":"field-changed"}"#,
    ] {
        assert_eq!(parse(raw), None, "{raw}");
    }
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
    assert!(!list.apply(2, DownloadEvent::Started), "started once");
    assert!(list.apply(1, DownloadEvent::Saving(PathBuf::from("/d/a.txt"))));
    assert!(list.apply(1, DownloadEvent::Progress { received: 5, total: Some(10) }));
    assert!(!list.apply(1, DownloadEvent::Progress { received: 5, total: Some(10) }), "unchanged");
    assert!(list.apply(1, DownloadEvent::State(DownloadState::Cancelled)));
    assert!(!list.apply(1, DownloadEvent::State(DownloadState::Finished)), "stays cancelled");
    assert!(!list.apply(1, DownloadEvent::Progress { received: 10, total: Some(10) }), "no progress after the end");
    assert!(!list.apply(9, DownloadEvent::State(DownloadState::Finished)), "never started");
    let state = list.state(true, false);
    assert_eq!(state.items.iter().map(|i| i.id.as_str()).collect::<Vec<_>>(), ["d2", "d1"]);
    let first = &state.items[1];
    assert_eq!((first.name.as_deref(), first.path.as_deref()), (Some("a.txt"), Some("/d/a.txt")));
    assert_eq!((first.state, first.received, first.total), (DownloadState::Cancelled, 5, Some(10)));
    assert!(!state.open && list.toggle() && list.state(false, false).open);
}
```

A download's id in a bar message is only ever `d` and a number the list
could have given, so `cancel-download`, `pause-download` and
`resume-download` carry nothing else into Rust.
This fails if the id check is loosened or dropped from `parse`.

```rust
#[test]
fn cancel_download_takes_only_a_download_id() {
    assert_eq!(download_id("d1"), Some(1));
    assert_eq!(download_id("d9999999999999999999"), Some(9_999_999_999_999_999_999));
    for bad in ["", "d", "d0", "d01", "e1", "d1x", "d-1", "D1", " d1", "d99999999999999999999"] {
        assert_eq!(download_id(bad), None, "{bad:?}");
    }
    assert_eq!(parse(r#"{"type":"cancel-download","id":"d7"}"#), Some(ChromeMessage::CancelDownload { id: "d7".into() }));
    assert_eq!(parse(r#"{"type":"cancel-download","id":"../x"}"#), None);
    assert_eq!(parse(r#"{"type":"pause-download","id":"d2"}"#), Some(ChromeMessage::PauseDownload { id: "d2".into() }));
    assert_eq!(parse(r#"{"type":"resume-download","id":"e2"}"#), None);
    assert_eq!(parse(r#"{"type":"toggle-downloads"}"#), Some(ChromeMessage::ToggleDownloads {}));
    assert_eq!(parse(r#"{"type":"toggle-downloads","id":"d1"}"#), None);
}
```

While the list is open the bar's view is taller, by at most
`DOWNLOADS_HEIGHT` and at most half of what is below the bar, and the
pane and the pages start below it; closed, the layout is as before. This
fails if the list's height isn't given to the bar, or can squeeze the
pages to nothing in a short window.

```rust
#[test]
fn the_open_downloads_list_makes_the_bar_taller() {
    assert_eq!(bar_height(800, false), BAR_HEIGHT);
    assert_eq!(bar_height(800, true), BAR_HEIGHT + DOWNLOADS_HEIGHT);
    assert_eq!(bar_height(MIN_HEIGHT, true), BAR_HEIGHT + (MIN_HEIGHT - BAR_HEIGHT) / 2);
    assert_eq!(bar_height(0, true), bar_height(MIN_HEIGHT, true));
    let mut ui = Ui::new(Navigator::from_rows(Vec::new()), String::new());
    let closed = ui.layout(1200, 800);
    assert_eq!(closed, arrange(1200, 800, false, Content::None));
    ui.downloads.toggle();
    let open = ui.layout(1200, 800);
    let bar = BAR_HEIGHT + DOWNLOADS_HEIGHT;
    assert_eq!(open.bar, Rect { x: 0, y: 0, width: 1200, height: bar });
    assert_eq!(open.area, Rect { x: 0, y: bar, width: 1200, height: 800 - bar });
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
