# Rows: tests

These tests check the rules set out in `rows.md`, one test per rule: rows of
one or two pages, the selection, the focus, New, a typed URL, moving,
pairing, unpairing and closing, ids, and unknown ids. A test then applies a
few thousand random operations and checks the model's invariants after each.
The last group checks the file, `navigator.toml` version 2.
They are the body of the `tests` module inside `rows`, so `super::*` is the
rows module.

```rust
use super::*;
use std::collections::HashSet;
```

## Fixtures

`page` makes a page whose title is its id; a web page gets a URL, a terminal
none. `row` makes a row.

```rust
fn page(id: &str, kind: Kind) -> Page {
    let url = match kind {
        Kind::Page => format!("https://{id}.example/"),
        Kind::Terminal => String::new(),
    };
    Page { id: id.to_string(), title: id.to_string(), url, kind }
}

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

fn page_ids(r: &Row) -> Vec<String> {
    let mut v = vec![r.left.id.clone()];
    if let Some(p) = &r.right {
        v.push(p.id.clone());
    }
    v
}

fn get<'a>(n: &'a Navigator, id: &str) -> &'a Row {
    n.rows().iter().find(|r| r.id == id).unwrap_or_else(|| panic!("no row {id}"))
}

fn focused(n: &Navigator) -> Option<String> {
    n.focused_page().map(|p| p.id.clone())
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

fn snap(n: &Navigator) -> Snapshot {
    let selected = n.selected().map(str::to_string);
    let focus = selected.as_ref().map(|_| n.focus());
    Snapshot { rows: n.rows().to_vec(), selected, focus, focused: focused(n) }
}
```

## 1. A row holds one or two pages, never more

A row's type holds a left page and an optional right one, so it can't hold
three or none. What is left to test is that no operation tries: pairing into
a two-page row, on either side, is refused and changes nothing, with page and
row in the same folder so that the full row is the only reason. As a
positive control, pairing into a single row succeeds, and pairing into it
again once it is a pair is refused.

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

## 2. At most one row is selected

A new navigator and a loaded one have nothing selected (D54), and a loaded
one keeps its rows as given. With nothing selected, `focus()` is Left. `select` of a known row selects it, and
selecting another replaces it; an unknown row returns false and leaves the
selection alone.

```rust
#[test]
fn selection_is_one_row_or_none() {
    let n = Navigator::new();
    assert!(n.rows().is_empty());
    assert_eq!(n.selected(), None);
    assert_eq!(n.focus(), Side::Left);
    assert!(n.focused_page().is_none());

    let mut n = sample();
    assert_eq!(n.rows(), sample_rows().as_slice());
    assert_eq!(n.selected(), None);
    assert_eq!(n.focus(), Side::Left);
    assert!(n.focused_page().is_none());

    assert!(n.select("r2"));
    assert_eq!(n.selected(), Some("r2"));
    assert!(n.select("r3"));
    assert_eq!(n.selected(), Some("r3"));
    assert!(!n.select("r9"));
    assert_eq!(n.selected(), Some("r3"));
}
```

## 3. The focus

A single-page row counts as both sides: whichever half is clicked, its only
page is focused, and `focus()` stays Left. No hidden side is kept for a
single row, so nothing remembered there can decide the focus later.

```rust
#[test]
fn a_single_row_counts_as_both_sides() {
    let mut n = sample();
    assert!(n.select("r1"));
    assert_eq!(focused(&n).as_deref(), Some("p1"));
    n.click(Side::Right);
    assert_eq!(n.focus(), Side::Left);
    assert_eq!(focused(&n).as_deref(), Some("p1"));
    n.click(Side::Left);
    assert_eq!(n.focus(), Side::Left);
    assert_eq!(focused(&n).as_deref(), Some("p1"));
}
```

When one half of the selected pair closes, the row left is a single row, so
the focus is Left, whichever half was clicked and whichever half closed.

```rust
#[test]
fn closing_half_of_the_selected_pair_leaves_the_focus_left() {
    for (closing, staying) in [("e1", "e2"), ("e2", "e1")] {
        for clicked in [Side::Left, Side::Right] {
            let mut n = sample();
            assert!(n.select("r2"));
            n.click(clicked);
            assert!(n.close(closing));
            assert_eq!(n.focus(), Side::Left, "{closing} closed, {clicked:?} clicked");
            assert_eq!(focused(&n).as_deref(), Some(staying), "{closing} closed, {clicked:?} clicked");
        }
    }
}
```

Pairing a page into the selected row, a single row, focuses the dropped
page, on whichever side it lands. A click on the single row beforehand makes
no difference: the click on Right before a drop on Left, and the click on
Left before a drop on Right, are the cases a remembered side would get
wrong.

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
            assert_eq!(n.focus(), side, "dropped {side:?}, {clicked:?} clicked");
            assert_eq!(focused(&n).as_deref(), Some("p2"), "dropped {side:?}, {clicked:?} clicked");
        }
    }
}
```

In a pair, a click moves the focus to the half clicked.

```rust
#[test]
fn a_click_moves_the_focus() {
    let mut n = sample();
    assert!(n.select("r2"));
    assert_eq!(n.focus(), Side::Left);
    assert_eq!(focused(&n).as_deref(), Some("e1"));
    n.click(Side::Right);
    assert_eq!(n.focus(), Side::Right);
    assert_eq!(focused(&n).as_deref(), Some("e2"));
    n.click(Side::Left);
    assert_eq!(n.focus(), Side::Left);
    assert_eq!(focused(&n).as_deref(), Some("e1"));
}
```

Selecting another row puts the focus on its left, including when coming back
to a pair whose right half had the focus. The control is that the focus was
on the right before.

```rust
#[test]
fn selecting_another_row_focuses_its_left() {
    let mut n = sample();
    assert!(n.select("r2"));
    n.click(Side::Right);
    assert_eq!(n.focus(), Side::Right);
    assert!(n.select("r4"));
    assert_eq!(n.focus(), Side::Left);
    assert_eq!(focused(&n).as_deref(), Some("p2"));
    assert!(n.select("r2"));
    assert_eq!(n.focus(), Side::Left);
    assert_eq!(focused(&n).as_deref(), Some("e1"));
}
```

The focus is never saved. The rows are what is saved (D44), so a click that
moves the focus must leave the rows exactly as they were, and rows loaded
back have nothing selected. The control is that the click did move the
focus.

```rust
#[test]
fn the_focus_is_not_part_of_the_rows() {
    let mut n = sample();
    assert!(n.select("r2"));
    let before = n.rows().to_vec();
    n.click(Side::Right);
    assert_eq!(focused(&n).as_deref(), Some("e2"));
    assert_eq!(n.rows(), before.as_slice());
    let again = Navigator::from_rows(n.rows().to_vec());
    assert_eq!(again.selected(), None);
}
```

## 4. New

New makes a terminal in a new single row at the end, at the top level
(folder `""`), selects that row and focuses its page, and leaves the other
rows alone. It works on an empty navigator too.

```rust
#[test]
fn new_makes_a_selected_terminal_row_at_the_end() {
    let mut n = sample();
    assert!(n.select("r2"));
    n.click(Side::Right);
    let id = n.new_terminal();
    assert_eq!(n.rows().len(), 5);
    assert_eq!(&n.rows()[..4], sample_rows().as_slice());
    let last = &n.rows()[4];
    assert_eq!(last.left.id, id);
    assert_eq!(last.left.kind, Kind::Terminal);
    assert_eq!(last.folder, "");
    assert!(last.right.is_none());
    assert_eq!(n.selected(), Some(last.id.as_str()));
    assert_eq!(n.focus(), Side::Left);
    assert_eq!(focused(&n), Some(id));

    let mut empty = Navigator::new();
    let id = empty.new_terminal();
    assert_eq!(empty.rows().len(), 1);
    assert_eq!(focused(&empty), Some(id));
}
```

## 5. A typed URL

With a row selected, a typed URL navigates the focused page, even a
terminal (D42): it keeps its id, becomes a web page with that URL, and its
title becomes empty until the engine reports one. Nothing else changes,
neither the other rows nor the selection nor the focus.

```rust
#[test]
fn a_typed_url_navigates_the_focused_page_even_a_terminal() {
    let mut n = sample();
    assert!(n.select("r1"));
    let mut want = sample_rows();
    assert_eq!(n.typed("https://a.example/"), Typed::Navigated { page: "p1".to_string() });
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
    assert_eq!(n.typed("https://b.example/"), Typed::Navigated { page: "e2".to_string() });
    let r2 = get(&n, "r2");
    assert_eq!(r2.left, page("e1", Kind::Page));
    let mut e2 = page("e2", Kind::Page);
    e2.url = "https://b.example/".to_string();
    e2.title = String::new();
    assert_eq!(r2.right.as_ref(), Some(&e2));
    assert_eq!(r2.folder, "Local");
    assert_eq!(n.rows().len(), 4);
    assert_eq!(n.focus(), Side::Right);
    assert_eq!(focused(&n).as_deref(), Some("e2"));
}
```

With nothing selected, a typed URL makes a new page row at the end, at the
top level (folder `""`), selected and focused, and leaves the other rows
alone.

```rust
#[test]
fn a_typed_url_with_nothing_selected_makes_a_new_row() {
    let mut n = sample();
    let Typed::NewRow { page: id } = n.typed("https://c.example/") else {
        panic!("expected a new row");
    };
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
    assert!(matches!(empty.typed("https://d.example/"), Typed::NewRow { .. }));
    assert_eq!(empty.rows().len(), 1);
}
```

## 6. Moving a row

`to` is the row's place in the list after the move, clamped to the last
place. So moving the first of four rows to 1 swaps it with the second, where
"insert before the row now at 1" would leave the list as it was. The
selection and focus follow the row, and an unknown row is refused.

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

## 7. Pairing

A single page paired into a single row lands on the side given, and its old
row, now empty, disappears.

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
whole.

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

Pairing and the selection. When the page was the selected row's only page,
that row disappears, the row it was paired into becomes selected, and the
focus is on the side where it was dropped. When the page left a selected
pair, the pair, now a single row, stays selected with the focus on Left,
whichever half was focused and whichever half left.

```rust
#[test]
fn pairing_the_selected_rows_only_page_selects_its_new_row() {
    for side in [Side::Left, Side::Right] {
        let mut n = sample();
        assert!(n.select("r4"));
        assert!(n.pair("p2", "r1", side));
        assert_eq!(n.selected(), Some("r1"));
        assert_eq!(n.focus(), side);
        assert_eq!(focused(&n).as_deref(), Some("p2"));
    }
}

#[test]
fn pairing_out_of_the_selected_pair_keeps_it_selected() {
    for (leaving, staying) in [("e1", "e2"), ("e2", "e1")] {
        for clicked in [Side::Left, Side::Right] {
            let mut n = sample();
            assert!(n.select("r2"));
            n.click(clicked);
            assert!(n.pair(leaving, "r3", Side::Right));
            assert_eq!(n.selected(), Some("r2"), "{leaving} left, {clicked:?} clicked");
            assert_eq!(n.focus(), Side::Left, "{leaving} left, {clicked:?} clicked");
            assert_eq!(focused(&n).as_deref(), Some(staying), "{leaving} left, {clicked:?} clicked");
        }
    }
}
```

Pairing is refused, with nothing changed, into a two-page row, into the
page's own row, into a row in another folder (G15), and with an unknown page
or row. The positive control is that after all of them a valid pairing still
succeeds.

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

## 8. Unpairing

A pair becomes two single rows in its place, left page first, both in the
pair's folder. The left page stays in the original row, which keeps its id;
the right page goes into a new row, with a new id, right after it. On a
single row, or an unknown one, it is refused.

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
selected, it stays selected.

```rust
#[test]
fn unpairing_the_selected_pair_keeps_its_left_selected() {
    for clicked in [Side::Left, Side::Right] {
        let mut n = sample();
        assert!(n.select("r2"));
        n.click(clicked);
        assert!(n.unpair("r2"));
        assert_eq!(n.selected(), Some("r2"), "{clicked:?} clicked");
        assert_eq!(n.focus(), Side::Left, "{clicked:?} clicked");
        assert_eq!(focused(&n).as_deref(), Some("e1"), "{clicked:?} clicked");
    }

    let mut n = sample();
    assert!(n.select("r4"));
    assert!(n.unpair("r2"));
    assert_eq!(n.selected(), Some("r4"));
    assert_eq!(focused(&n).as_deref(), Some("p2"));
}
```

## 9. Closing

Closing a single row's page removes the row; closing one page of a pair
leaves the other as a single row in the same place. A closed page is gone.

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

When the selected row disappears, nothing is selected (D54), and `focus()`
is Left, even if the right half was clicked before. The control:
closing one page of the selected pair keeps it selected, and closing a page
in another row leaves the selection alone.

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
    assert_eq!(n.focus(), Side::Left);
    assert!(n.focused_page().is_none());
}
```

Closing the focused page of a pair moves the focus to the remaining page,
from either side. Closing the unfocused page keeps the focused one focused,
even though it moves to the left.

```rust
#[test]
fn closing_the_focused_half_focuses_the_other() {
    let mut n = sample();
    assert!(n.select("r2"));
    n.click(Side::Right);
    assert!(n.close("e2"));
    assert_eq!(focused(&n).as_deref(), Some("e1"));

    let mut n = sample();
    assert!(n.select("r2"));
    assert!(n.close("e1"));
    assert_eq!(focused(&n).as_deref(), Some("e2"));

    let mut n = sample();
    assert!(n.select("r2"));
    n.click(Side::Right);
    assert!(n.close("e1"));
    assert_eq!(focused(&n).as_deref(), Some("e2"));
}
```

## 10. Ids

Every page id is unique among the pages, every row id among the rows, and a
new id is never one already present. The rows here take ids a counter might
reach next, so New, a typed URL and unpairing are each checked against them.

```rust
fn all_page_ids(n: &Navigator) -> Vec<String> {
    n.rows().iter().flat_map(page_ids).collect()
}

fn assert_ids_unique(n: &Navigator) {
    let pages = all_page_ids(n);
    let unique: HashSet<&String> = pages.iter().collect();
    assert_eq!(unique.len(), pages.len(), "page ids repeat: {pages:?}");
    let rows = row_ids(n);
    let unique: HashSet<&String> = rows.iter().collect();
    assert_eq!(unique.len(), rows.len(), "row ids repeat: {rows:?}");
}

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
        let id = n.new_terminal();
        assert!(!pages.contains(&id), "new terminal reused {id}");
        let new_row = n.selected().unwrap().to_string();
        assert!(!rows.contains(&new_row), "new row reused {new_row}");
        assert_ids_unique(&n);

        // Close it so nothing is selected, then type: a new page row.
        assert!(n.close(&id));
        let pages: HashSet<String> = all_page_ids(&n).into_iter().collect();
        let rows: HashSet<String> = row_ids(&n).into_iter().collect();
        let Typed::NewRow { page: id } = n.typed("https://e.example/") else {
            panic!("expected a new row");
        };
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

## 11. Unknown ids

Every operation that takes an id, given one no row or page has, returns
false or changes nothing, and doesn't panic. A click with nothing selected
changes nothing either. Both an empty and a loaded navigator are checked,
the loaded one with and without a selection. The empty string is an unknown
id too.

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

## Random operations

A fixed-seed sequence of a few thousand random operations, drawn from every
operation above, with ids picked from the current rows or unknown. After each
operation the model's invariants are checked:

- page ids are unique among pages, and row ids among rows;
- the selection is a row that exists, or none, and with none `focus()` is
  Left;
- whenever a row is selected, the focused page is the page on the side
  `focus()` names in that row, so a single row's focus is Left.

That no row is empty or holds more than two pages is not checked here: a
`Row` has one left page and an optional right one, so neither can be built.

Each operation's result is also checked against what the rules say it
should be, and an operation that returns false must have changed nothing.
New, a typed URL, pairing and unpairing are checked further, as their tests
above pin them: new rows are at the top level, a navigated page's title is
empty, pairing and unpairing move the selection and focus as stated, and an
unpaired row keeps its id with the right page in a new row after it.

The generator is a 64-bit linear congruential generator with Knuth's MMIX
constants; its high bits are used, since the low ones of an LCG cycle
quickly.

```rust
struct Lcg(u64);

impl Lcg {
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        self.0 >> 33
    }

    fn below(&mut self, n: usize) -> usize {
        (self.next() % n as u64) as usize
    }

    fn side(&mut self) -> Side {
        if self.next() % 2 == 0 { Side::Left } else { Side::Right }
    }
}

fn pick(rng: &mut Lcg, ids: &[String]) -> String {
    if ids.is_empty() || rng.below(10) == 0 {
        "unknown".to_string()
    } else {
        ids[rng.below(ids.len())].clone()
    }
}

fn check_invariants(n: &Navigator, step: usize) {
    assert_ids_unique(n);
    match n.selected() {
        None => assert_eq!(n.focus(), Side::Left, "step {step}: nothing selected but the focus is Right"),
        Some(sel) => {
            let r = n.rows().iter().find(|r| r.id == sel).unwrap_or_else(|| panic!("step {step}: selected {sel} is gone"));
            let f = n.focused_page().unwrap_or_else(|| panic!("step {step}: a row is selected but no page is focused"));
            let on_side = match n.focus() {
                Side::Left => Some(&r.left),
                Side::Right => r.right.as_ref(),
            };
            assert_eq!(on_side, Some(f), "step {step}: focus {:?} in row {sel} is not the focused page {}", n.focus(), f.id);
        }
    }
}

fn row_of<'a>(n: &'a Navigator, page: &str) -> Option<&'a Row> {
    n.rows().iter().find(|r| page_ids(r).iter().any(|p| p == page))
}

#[test]
fn random_operations_keep_the_invariants() {
    let mut rng = Lcg(0x5eed_0f_a11_7e575);
    let mut n = sample();
    check_invariants(&n, 0);
    for step in 1..=5000 {
        let before = snap(&n);
        let rows = row_ids(&n);
        let pages = all_page_ids(&n);
        // Keep the list from growing without bound: past 12 rows, close.
        let op = if rows.len() > 12 { 8 } else { rng.below(9) };
        let (ok, expected) = match op {
            0 => {
                let r = pick(&mut rng, &rows);
                (n.select(&r), rows.contains(&r))
            }
            1 => {
                n.click(rng.side());
                (true, true)
            }
            2 => {
                let id = n.new_terminal();
                assert_eq!(focused(&n), Some(id), "step {step}");
                let last = n.rows().last().unwrap();
                assert_eq!(n.selected(), Some(last.id.as_str()), "step {step}");
                assert_eq!(last.folder, "", "step {step}");
                (true, true)
            }
            3 => {
                let was = before.focused.clone();
                match (n.typed("https://r.example/"), was) {
                    (Typed::Navigated { page }, Some(f)) => {
                        assert_eq!(page, f, "step {step}");
                        assert_eq!(n.focused_page().unwrap().title, "", "step {step}");
                        assert_eq!(n.selected(), before.selected.as_deref(), "step {step}");
                        assert_eq!(n.rows().len(), before.rows.len(), "step {step}");
                    }
                    (Typed::NewRow { page }, None) => {
                        let last = n.rows().last().unwrap();
                        assert_eq!(last.left.id, page, "step {step}");
                        assert_eq!(last.folder, "", "step {step}");
                        assert_eq!(n.selected(), Some(last.id.as_str()), "step {step}");
                    }
                    (t, was) => panic!("step {step}: typed gave {t:?} with focus {was:?}"),
                }
                assert_eq!(n.focused_page().unwrap().url, "https://r.example/", "step {step}");
                (true, true)
            }
            4 => {
                let r = pick(&mut rng, &rows);
                let to = rng.below(rows.len() + 3);
                (n.move_row(&r, to), rows.contains(&r))
            }
            5 => {
                let p = pick(&mut rng, &pages);
                let r = pick(&mut rng, &rows);
                let side = rng.side();
                let from = row_of(&n, &p).map(|x| (x.id.clone(), x.right.is_some()));
                let expected = match (row_of(&n, &p), n.rows().iter().find(|x| x.id == r)) {
                    (Some(from), Some(into)) => from.id != into.id && into.right.is_none() && from.folder == into.folder,
                    _ => false,
                };
                let ok = n.pair(&p, &r, side);
                if ok {
                    let into = get(&n, &r);
                    let landed = match side {
                        Side::Left => &into.left.id,
                        Side::Right => &into.right.as_ref().unwrap().id,
                    };
                    assert_eq!(landed, &p, "step {step}");
                    let (from, was_pair) = from.unwrap();
                    if before.selected.as_deref() == Some(r.as_str()) {
                        assert_eq!(n.selected(), Some(r.as_str()), "step {step}");
                        assert_eq!(n.focus(), side, "step {step}");
                        assert_eq!(focused(&n), Some(p.clone()), "step {step}");
                    }
                    if before.selected.as_deref() == Some(from.as_str()) {
                        if was_pair {
                            assert_eq!(n.selected(), Some(from.as_str()), "step {step}");
                            assert_eq!(n.focus(), Side::Left, "step {step}");
                        } else {
                            assert_eq!(n.selected(), Some(r.as_str()), "step {step}");
                            assert_eq!(n.focus(), side, "step {step}");
                            assert_eq!(focused(&n), Some(p.clone()), "step {step}");
                        }
                    }
                }
                (ok, expected)
            }
            6 => {
                let r = pick(&mut rng, &rows);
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
                        assert_eq!(n.focus(), Side::Left, "step {step}");
                    }
                }
                (ok, expected)
            }
            7 => {
                // Unknown ids into every operation that takes one.
                let ok = n.select("nope") | n.move_row("nope", 0) | n.pair("nope", "nope", Side::Left) | n.unpair("nope") | n.close("nope");
                (ok, false)
            }
            _ => {
                let p = pick(&mut rng, &pages);
                (n.close(&p), pages.contains(&p))
            }
        };
        assert_eq!(ok, expected, "step {step}: op {op} returned {ok}");
        if !ok {
            assert_eq!(snap(&n), before, "step {step}: op {op} returned false but changed something");
        }
        check_invariants(&n, step);
    }
}
```

## The file

These tests check `navigator.toml` version 2 (D44): the rows survive the
file, nothing else is written, a version-1 file is converted, a damaged file
is reported, ids made after loading are new, and the file's text changes
exactly when the rows do. Keeping a damaged file aside, and writing only
when the text changed, are `main.rs`'s part, checked by the integration
tests of T8 and T12.

The sample above has ids the file refuses (`r1`, `p1`), so the file tests
use their own rows, every id of the form `valid_id` accepts: a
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

fn file_sample() -> Navigator {
    Navigator::from_rows(file_rows())
}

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

One random operation, drawn from every operation the model has, with ids
picked from the current rows or unknown. Typed URLs include text that TOML
has to escape. As in the invariants test, the list is kept from growing
past 12 rows by closing.

```rust
const URLS: [&str; 6] = [
    "https://r.example/",
    "https://x/\"quoted\"\\back",
    "https://x/[[row]]",
    "line\nbreak",
    "https://x/\u{202e}rtl'''",
    "",
];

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
            n.new_terminal();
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

### 12. The rows survive the file

The file sample, an empty navigator and a single new terminal each come back
from the file with identical rows: ids, folders, sides and pages, in order.
Writing what was read gives the same text again, so a navigator read from
the file and not changed is never found to differ from it. Nothing is
selected after reading (D54).

```rust
#[test]
fn hand_made_rows_survive_the_file() {
    let mut one = Navigator::new();
    one.new_terminal();
    for n in [file_sample(), Navigator::new(), one] {
        let again = reload(&n);
        assert_eq!(again.rows(), n.rows());
        assert_eq!(again.selected(), None);
        assert_eq!(again.to_toml(), n.to_toml());
    }
}
```

Titles, URLs and folders holding quotes, backslashes, line breaks, TOML
syntax, control characters and bidirectional marks survive too.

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
reading.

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

### 13. Nothing else is written

The text written is the same whichever row is selected and whichever half
has the focus, or with none selected. It is version 2, first, and holds
only the keys D44 names: `version` and `row` at the top, `id`, `folder`,
`left` and `right` in a row, and `id`, `title`, `url` and `kind` in a page.
The check reads the text as TOML, so it doesn't depend on how the writer
lays it out.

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

#[test]
fn neither_the_selection_nor_the_focus_is_written() {
    let mut n = file_sample();
    let text = n.to_toml();
    assert_only_rows(&text);
    for r in row_ids(&n) {
        assert!(n.select(&r));
        assert_eq!(n.to_toml(), text, "{r} selected");
        for side in [Side::Right, Side::Left, Side::Right] {
            n.click(side);
            assert_eq!(n.to_toml(), text, "{r} selected, {side:?} clicked");
        }
    }
    assert_only_rows(&Navigator::new().to_toml());
}
```

A navigator selected and focused by random operations writes exactly the
text a copy of its rows with nothing selected writes, and only the keys
above.

```rust
#[test]
fn random_navigators_write_only_their_rows() {
    let mut rng = Lcg(0x0f0c_5dea);
    let mut n = file_sample();
    for step in 1..=1000 {
        random_op(&mut n, &mut rng);
        let text = n.to_toml();
        assert_eq!(text, Navigator::from_rows(n.rows().to_vec()).to_toml(), "step {step}");
        assert_only_rows(&text);
    }
}
```

### 14. A version-1 file is converted

`VERSION_1` is a version-1 file in the format of D31: a terminal with no URL and no folder, a page in a
folder, and a page at the top level, with ids that skip.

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
Nothing is selected.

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
navigator.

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
row ids included, and writes the same text again.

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

### 15. A damaged file is reported

`VERSION_2` is a version-2 file written by hand in the shape D44 gives, and
reads to the rows it describes, as a positive control for the damaged
variants below, each built from pieces of it.

```rust
fn page_toml(table: &str, id: &str, kind: &str) -> String {
    format!("[{table}]\nid = \"{id}\"\ntitle = \"t {id}\"\nurl = \"https://{id}.example/\"\nkind = \"{kind}\"\n")
}

fn row_toml(id: &str) -> String {
    format!("[[row]]\nid = \"{id}\"\nfolder = \"\"\n")
}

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
repeated page or row id; an id `ipc` would refuse, for a row or a page; a
row with a right page and no left, or with none; a third page, as another
key or as a list of pages; a page that isn't a table; and version-1 text
that is itself damaged or holds rows.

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

The "left as a list" case writes `[[row.left]]` twice, an array of two pages
where one table is expected; it is valid TOML, so only the format refuses it.

### 16. Ids made after loading are new

New, a typed URL with nothing selected, and unpairing, repeated, never give
an id the file held, for a page or a row, nor one given before. This holds
for the file sample, whose highest id is a row's, for a converted
version-1 file, and for a file whose ids are sparse and large.

```rust
#[test]
fn ids_made_after_loading_are_new() {
    let sparse = format!(
        "version = 2\n{}{}{}{}",
        row_toml("e40"),
        page_toml("row.left", "e999999", "page"),
        page_toml("row.right", "e7", "page"),
        format!("{}{}", row_toml("e123456"), page_toml("row.left", "e3", "terminal")),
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
            let id = n.new_terminal();
            fresh(&n, id, &mut seen);
            let r = n.selected().unwrap().to_string();
            fresh(&n, r, &mut seen);
            let focused = n.focused_page().unwrap().id.clone();
            assert!(n.close(&focused));
            let Typed::NewRow { page } = n.typed("https://e.example/") else { panic!("expected a new row") };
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

### 16a. A file the navigator can't continue from is damaged (B12)

A loaded navigator makes its new ids from the highest id it read, and an id
past nine digits is one `valid_id` refuses, so the file would not read
again and `ipc` would refuse the id. A file holding such an id, or one
whose next id would be invalid, is damaged, as D31 treats a file that can't
be read (B12).

`edge_file` is a version-2 file with one row: the row, its left page and an
optional right page, with the given ids. `edge_v1` is a version-1 file with
one entry. The highest id is put in each place it can be: the row, the left
page, the right page.

```rust
fn edge_file(row: &str, left: &str, right: Option<&str>) -> String {
    let mut text = format!("version = 2\n{}{}", row_toml(row), page_toml("row.left", left, "terminal"));
    if let Some(r) = right {
        text.push_str(&page_toml("row.right", r, "page"));
    }
    text
}

fn edge_v1(id: &str) -> String {
    format!("version = 1\n[[entry]]\nid = \"{id}\"\ntitle = \"Terminal\"\nkind = \"terminal\"\n")
}
```

The positive control: files whose highest id is `e999999995` load, in every
place, and a new row made from them has a page and a row id `valid_id`
accepts, and is saved to a file that reads again. So the tests below can't
pass by every edge file being refused. The control sits two rows below the
edge: its new row takes `e999999996` and `e999999997`, so the saved file
still has room for one more row, and must read again.

```rust
#[test]
fn a_file_just_below_the_last_ids_loads_and_continues() {
    for text in [
        edge_file("e999999995", "e1", None),
        edge_file("e1", "e999999995", None),
        edge_file("e1", "e2", Some("e999999995")),
    ] {
        let mut n = Navigator::from_toml(&text).unwrap_or_else(|d| panic!("control: {d:?}\n{text}"));
        let page = n.new_terminal();
        let row = n.selected().unwrap().to_string();
        assert!(valid_id(&page) && valid_id(&row), "control: new ids {page:?}, {row:?} from\n{text}");
        assert!(Navigator::from_toml(&n.to_toml()).is_ok(), "control: the saved file reads again");
    }
}
```

The claim itself: a file whose next row's two ids would not both be valid
is damaged, wherever its highest id is, in version 2 and version 1. That is
a file holding `e999999999` (the next id is `e1000000000`) or `e999999998`
(the next row's own id would be `e1000000000`). Today such a file loads.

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

An id with too many digits is damaged too. This holds already (`valid_id`
refuses it); it is here so a fix that widens ids can't lose it.

```rust
#[test]
fn a_file_with_an_id_of_too_many_digits_is_damaged() {
    for text in [
        edge_file("e9999999999", "e1", None),
        edge_file("e1", "e9999999999", None),
        edge_file("e1", "e2", Some("e1000000000")),
        edge_v1("e9999999999"),
    ] {
        assert!(Navigator::from_toml(&text).is_err(), "read:\n{text}");
    }
}
```

Whatever the boundary, the id a loaded navigator makes next is one
`valid_id` accepts: from every edge file that loads, the page id of the
first new row is checked. The edge files run from small ids to past nine
digits, in each place, and in version 1. The control is that some files
load and are checked, so the loop can't pass on no files. The count asked
for is the eight version-2 files below `e999999997` (`e1`, `e9`,
`e99999999` and `e999999997`, each as a row's and a right page's id), which
load under any rule; which version-1 files load depends on the ids a
conversion gives its rows, which this claim doesn't fix.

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

#[test]
fn every_file_that_loads_makes_a_valid_next_id() {
    let mut checked = 0;
    for text in edge_files() {
        let Ok(mut n) = Navigator::from_toml(&text) else { continue };
        let page = n.new_terminal();
        assert!(valid_id(&page), "next id {page:?} from\n{text}");
        checked += 1;
    }
    assert!(checked >= 8, "control: only {checked} files loaded");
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

```rust
#[test]
fn every_file_that_loads_can_save_its_first_new_row() {
    let mut reread = 0;
    for text in edge_files() {
        let Ok(mut n) = Navigator::from_toml(&text) else { continue };
        let page = n.new_terminal();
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

### 17. The file changes exactly when the rows do

`main.rs` writes the file only when `to_toml` gives text other than what
the file holds, so the text must change exactly when the rows do. Selecting,
clicking, and every refused operation leave the text as it was.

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
another place, pairing on either side, unpairing, and closing either a single
row's page or one half of a pair. Each starts from the file sample, read
from its file. Pairing is within the `Local` folder, from the pair `e3` into
the single row `e6`.

```rust
#[test]
fn every_change_to_the_rows_changes_what_is_written() {
    let fresh = || Navigator::from_toml(&file_sample().to_toml()).unwrap();
    let text = fresh().to_toml();
    let cases: [(&str, fn(&mut Navigator) -> bool); 10] = [
        ("new", |n| !n.new_terminal().is_empty()),
        ("typed, nothing selected", |n| matches!(n.typed("https://t.example/"), Typed::NewRow { .. })),
        ("typed over a page", |n| n.select("e6") && matches!(n.typed("https://t.example/"), Typed::Navigated { .. })),
        ("typed over a terminal", |n| n.select("e1") && matches!(n.typed("https://t.example/"), Typed::Navigated { .. })),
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
changes no row, so it changes no text either.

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

## 18. Titles and URLs

`set_url` and `set_title` record what a page reports. Each returns whether
the page changed, and `saves` checks every call against the saved text: a
call reports a change exactly when `to_toml` then writes different text.

```rust
fn saves(n: &mut Navigator, set: impl FnOnce(&mut Navigator) -> bool) -> bool {
    let before = n.to_toml();
    let changed = set(n);
    assert_eq!(changed, n.to_toml() != before, "the result must say whether the saved text changed");
    changed
}

fn url_of(n: &Navigator, id: &str) -> String {
    n.page(id).unwrap().url.clone()
}

fn title_of(n: &Navigator, id: &str) -> String {
    n.page(id).unwrap().title.clone()
}
```

A URL is set on the page with that id, on either side of a row or on a
terminal, and setting the same URL again is no change.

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

A URL of `MAX_URL` bytes is kept; one byte more is refused whole, and the page
keeps its old URL. The limit is in bytes: a URL of two-byte characters is
refused at half as many characters.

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

A title is trimmed, then set; the same title again, with or without the
spaces, is no change. A title that is empty after trimming is ignored, and
the page keeps its old one.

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

A title of `MAX_TITLE_CHARS` characters is kept whole; a longer one is cut to
that many characters, counted as characters (two-byte ones here, so a cut
in bytes would differ). The same long title arriving again is no change.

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
is a row's id, which names no page.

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
