# Rows: tests

These tests check the rules set out in `rows.md`, one test per rule: rows of
one or two pages, the selection, the focus, New, a typed URL, moving,
pairing, unpairing and closing, ids, and unknown ids. A last test applies a
few thousand random operations and checks the model's invariants after each.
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
