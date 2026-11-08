# Layout: tests

These tests pin down the promises made in `layout.md`: the bar spans the top,
the views never overlap and cover the window exactly, the pane takes its
fixed column only when open, and sizes below the minimum are clamped rather
than producing an empty or underflowing view. They are the body of the
`tests` module inside `layout`, so `super::*` is the layout module.

```rust
use super::*;
```

## The bar and the content

With the pane closed, the window is just the bar and the content. At a few
common sizes, the bar is the full width at the top, and the content is the
full width and the rest of the height.

```rust
#[test]
fn bar_spans_the_top_and_content_fills_the_rest() {
    for (w, h) in [(1200, 800), (1920, 1080), (800, 600)] {
        let l = compute(w, h, false);
        assert_eq!(l.bar, Rect { x: 0, y: 0, width: w, height: BAR_HEIGHT });
        assert_eq!(l.content, Rect { x: 0, y: BAR_HEIGHT, width: w, height: h - BAR_HEIGHT });
    }
}
```

The content starts exactly where the bar ends, and the two heights add up to
the window's: no gap and no overlap.

```rust
#[test]
fn views_never_overlap_and_cover_the_window() {
    let l = compute(1024, 768, false);
    assert_eq!(l.bar.y + l.bar.height, l.content.y);
    assert_eq!(l.bar.height + l.content.height, 768);
}
```

## The pane

When open, the pane is a column of its fixed width on the left below the bar,
the content moves right by that width, and the bar still spans the whole
window above both.

```rust
#[test]
fn the_open_pane_sits_left_of_the_content() {
    let l = compute(1200, 800, true);
    assert_eq!(l.pane, Some(Rect { x: 0, y: BAR_HEIGHT, width: PANE_WIDTH, height: 800 - BAR_HEIGHT }));
    assert_eq!(l.content, Rect { x: PANE_WIDTH, y: BAR_HEIGHT, width: 1200 - PANE_WIDTH, height: 800 - BAR_HEIGHT });
    assert_eq!(l.bar.width, 1200);
}
```

When closed, it has no rectangle at all (D14), and the content keeps the full
width from the left edge.

```rust
#[test]
fn the_closed_pane_takes_no_space() {
    let l = compute(1200, 800, false);
    assert_eq!(l.pane, None);
    assert_eq!(l.content.x, 0);
    assert_eq!(l.content.width, 1200);
}
```

## The minimum size

At the minimum width with the pane open, the page still gets a usable width
(at least 200 pixels), and the pane and content together fill the width.
This is the test that fails if `PANE_WIDTH` grows too close to `MIN_WIDTH`.

```rust
#[test]
fn the_pane_leaves_room_at_the_minimum_width() {
    let l = compute(MIN_WIDTH, MIN_HEIGHT, true);
    assert!(l.content.width >= 200);
    assert_eq!(l.pane.unwrap().width + l.content.width, MIN_WIDTH);
}
```

A window of exactly the minimum size is laid out like any other: no clamping
shows.

```rust
#[test]
fn the_minimum_size_lays_out_exactly() {
    let l = compute(MIN_WIDTH, MIN_HEIGHT, false);
    assert_eq!(l.bar, Rect { x: 0, y: 0, width: MIN_WIDTH, height: BAR_HEIGHT });
    assert_eq!(l.content, Rect { x: 0, y: BAR_HEIGHT, width: MIN_WIDTH, height: MIN_HEIGHT - BAR_HEIGHT });
}
```

Smaller windows, down to zero by zero, are laid out at the minimum, so the
content never gets a zero size and the subtractions never underflow.

```rust
#[test]
fn tiny_windows_are_clamped_to_the_minimum() {
    let l = compute(10, 10, false);
    assert_eq!(l.bar.width, MIN_WIDTH);
    assert_eq!(l.content.height, MIN_HEIGHT - BAR_HEIGHT);
    let l = compute(0, 0, false);
    assert!(l.content.height > 0 && l.content.width > 0);
}
```
