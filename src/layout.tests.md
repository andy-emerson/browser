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

## Arranging a row

The tests below pin down `arrange` and `ratio_at`: a row of none, one or two
pages (D37, D54), the split's divider and its drag (D39, spike T3), and the
minimum page width. A few helpers first.

`split` arranges a split at `ratio`. `available` is the width the two pages
share: the area less the divider.

```rust
fn split(w: u32, h: u32, pane_open: bool, ratio: f64) -> Arrangement {
    arrange(w, h, pane_open, Content::Split { ratio })
}

fn available(area: Rect) -> u32 {
    area.width - DIVIDER_WIDTH
}
```

`assert_tiles` checks that a split's left page, divider and right page exactly
tile its area, in that order from the left: each starts where the one before
ends, the last ends at the area's right edge, and all three have the area's
top and height. Their widths then sum to the area's, with no gap and no
overlap.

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

### Around the content

Whatever the row holds, the bar, the pane and the area are those of `compute`:
arranging a row changes nothing outside the content area.

```rust
#[test]
fn arranging_keeps_the_bar_pane_and_area_of_compute() {
    for (w, h) in [(1200, 800), (MIN_WIDTH, MIN_HEIGHT), (2560, 1440), (0, 0)] {
        for pane_open in [false, true] {
            let l = compute(w, h, pane_open);
            for content in [Content::None, Content::Single, Content::Split { ratio: 0.5 }, Content::Split { ratio: 0.8 }] {
                let a = arrange(w, h, pane_open, content);
                assert_eq!((a.bar, a.pane, a.area), (l.bar, l.pane, l.content), "{content:?}");
            }
        }
    }
}
```

### No row

With no row selected there are no content views and no divider (D54); the
area is still there, for the empty view.

```rust
#[test]
fn no_row_has_no_content_views() {
    for pane_open in [false, true] {
        let a = arrange(1200, 800, pane_open, Content::None);
        assert_eq!((a.left, a.divider, a.right), (None, None, None));
        assert_eq!(a.area, compute(1200, 800, pane_open).content);
    }
}
```

### One page

A single page fills the area: right of the pane when it is open, the whole
width when it is closed, and under the bar. There is no divider.

```rust
#[test]
fn a_single_page_fills_the_area() {
    let a = arrange(1200, 800, false, Content::Single);
    assert_eq!(a.left, Some(Rect { x: 0, y: BAR_HEIGHT, width: 1200, height: 800 - BAR_HEIGHT }));
    assert_eq!((a.divider, a.right), (None, None));

    let a = arrange(1200, 800, true, Content::Single);
    assert_eq!(a.left, Some(Rect { x: PANE_WIDTH, y: BAR_HEIGHT, width: 1200 - PANE_WIDTH, height: 800 - BAR_HEIGHT }));
    assert_eq!((a.divider, a.right), (None, None));
}
```

### Two pages

At 50/50 with the pane closed, the two pages and the divider tile the window
below the bar, left on the left, and the pages differ by at most a pixel.

```rust
#[test]
fn a_split_tiles_the_area_left_on_the_left() {
    let a = split(1200, 800, false, 0.5);
    assert_tiles(&a);
    let (l, r) = (a.left.unwrap(), a.right.unwrap());
    assert!(l.x < r.x);
    assert_eq!(l.width + DIVIDER_WIDTH + r.width, 1200);
    assert!(l.width.abs_diff(r.width) <= 1);
}
```

With the pane open, the split starts at the pane's right edge.

```rust
#[test]
fn a_split_starts_right_of_the_open_pane() {
    let a = split(1200, 800, true, 0.5);
    assert_tiles(&a);
    assert_eq!(a.left.unwrap().x, PANE_WIDTH);
    assert_eq!(a.left.unwrap().width + DIVIDER_WIDTH + a.right.unwrap().width, 1200 - PANE_WIDTH);
    assert!(a.left.unwrap().width.abs_diff(a.right.unwrap().width) <= 1);
}
```

At 50/50 the two pages differ by at most a pixel at every window width and
with the pane open or closed.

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
between them.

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

### Clamping

A ratio of 0 or 1, or past either end, still leaves both pages at least the
minimum width, at its nearest allowed place: the left page at the minimum for
0 and below, the right page at the minimum for 1 and above.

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
Which place it gets is not pinned.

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

An area too narrow for two minimum pages happens in normal use: at the
minimum window width with the pane open, the area is 220 pixels. There the
two pages split the available width equally whatever the ratio, and nothing
panics.

```rust
#[test]
fn a_narrow_area_splits_equally() {
    for ratio in RATIOS.into_iter().chain([f64::NAN]) {
        let a = split(MIN_WIDTH, MIN_HEIGHT, true, ratio);
        assert!(available(a.area) < 2 * MIN_PAGE_WIDTH);
        assert_tiles(&a);
        let (l, r) = (a.left.unwrap().width, a.right.unwrap().width);
        assert_eq!(l + r, MIN_WIDTH - PANE_WIDTH - DIVIDER_WIDTH);
        assert!(l.abs_diff(r) <= 1, "ratio {ratio}: {a:?}");
    }
}
```

Windows below the minimum, down to zero by zero, are split at the minimum
size like any other layout, without panicking.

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

### Dragging the divider

The divider's drag reports the pointer's x in window coordinates (spike T3).
`ratio_at` turns it into the ratio whose split centres the divider on x. The
same x is a different ratio with the pane open, since the area then starts
at the pane's edge: at x = 700 in a 1200-pixel window, the left page is 697
pixels with the pane closed and 437 with it open.

```rust
fn divider_centre(a: &Arrangement) -> f64 {
    let d = a.divider.unwrap();
    d.x as f64 + d.width as f64 / 2.0
}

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

Dragging to the area's middle gives 50/50.

```rust
#[test]
fn dragging_to_the_middle_is_fifty_fifty() {
    for (w, pane_open) in [(1200, false), (1200, true), (1921, false), (1921, true)] {
        let area = compute(w, 800, pane_open).content;
        let middle = area.x as f64 + area.width as f64 / 2.0;
        let a = split(w, 800, pane_open, ratio_at(w, pane_open, middle));
        assert!(a.left.unwrap().width.abs_diff(a.right.unwrap().width) <= 1, "{a:?}");
    }
}
```

`ratio_at` returns a ratio that is on screen: never NaN, and within the range
the minimum widths allow at the current geometry, so the ratio kept for the
split is the one the user sees. `ratio_range` is that range where the area has
room for two minimum pages: from a minimum left page to a minimum right page,
as shares of the available width. Where it hasn't, there is no range, and
`ratio_at` returns 0.5. `assert_on_screen` checks a ratio against it, allowing
for floating-point rounding.

```rust
fn ratio_range(w: u32, pane_open: bool) -> Option<(f64, f64)> {
    let avail = available(compute(w, MIN_HEIGHT, pane_open).content);
    (avail >= 2 * MIN_PAGE_WIDTH).then(|| {
        let (min, avail) = (MIN_PAGE_WIDTH as f64, avail as f64);
        (min / avail, (avail - min) / avail)
    })
}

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
Infinite and huge x are the same ends.

```rust
#[test]
fn dragging_past_the_ends_gives_the_ends_of_the_range() {
    for pane_open in [false, true] {
        let (lo, hi) = ratio_range(1200, pane_open).unwrap();
        let avail = available(compute(1200, 800, pane_open).content);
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
widths and with the pane open and closed, `ratio_at` gives a ratio on screen,
and its split centres the divider on x clamped to where the divider can go:
no closer to either edge of the area than a minimum page and half the
divider. Over the pane, or left of the window, that is the leftmost place.

```rust
#[test]
fn every_drag_centres_the_divider_once_clamped() {
    let half = DIVIDER_WIDTH as f64 / 2.0;
    for pane_open in [false, true] {
        for w in [700, 1000, 1200, 1679, 2560] {
            let area = compute(w, 800, pane_open).content;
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
without panicking, and the split stays equal.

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

### The pane and the window

Opening or closing the pane, or resizing the window, keeps the ratio: the left
page keeps its share of the width the pages have, and the views stay within
the window.

```rust
#[test]
fn the_pane_and_window_size_keep_the_ratio() {
    for ratio in [0.3, 0.5, 0.7] {
        for w in [1000, 1200, 1600, 2400] {
            for h in [MIN_HEIGHT, 800, 1440] {
                for pane_open in [false, true] {
                    let a = split(w, h, pane_open, ratio);
                    assert_tiles(&a);
                    assert_share(&a, ratio);
                    for v in [a.left.unwrap(), a.divider.unwrap(), a.right.unwrap()] {
                        assert!(v.x + v.width <= w && v.y + v.height <= h, "{a:?}");
                    }
                }
            }
        }
    }
}
```

### Whole pixels

Every rectangle is in whole pixels, so rounding could drift: a page could
shrink by a pixel as the window grows, or a pixel could go missing between
the views. A sweep of every window width from 300 to 3000, with the pane open
and closed, at each ratio in `RATIOS` and a few heights, checks that it
doesn't:

- the views tile the area exactly, and stay within the window as laid out
  (windows below the minimum are laid out at the minimum and clipped);
- the minimums hold;
- where the area is wide enough for two minimum pages, the left page has its
  share of the width to within a pixel (where it isn't, the split is equal,
  and the share is not checked);
- as the window widens by a pixel, neither page narrows, and together they
  widen by exactly that pixel.

```rust
#[test]
fn whole_pixels_never_drift_over_window_widths() {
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
}
```

A single page and no row are swept the same way: at every width, a single
page is exactly the area, and no row has no views.

```rust
#[test]
fn single_and_none_hold_at_every_width() {
    for pane_open in [false, true] {
        for w in 300..=3000 {
            let area = compute(w, 800, pane_open).content;
            let a = arrange(w, 800, pane_open, Content::Single);
            assert_eq!((a.left, a.divider, a.right), (Some(area), None, None));
            let a = arrange(w, 800, pane_open, Content::None);
            assert_eq!((a.area, a.left, a.divider, a.right), (area, None, None, None));
        }
    }
}
```

### Very wide windows

No window is this wide, but nothing in the arithmetic should overflow or
panic on the way to `u32::MAX`. At widths doubling from 3000 up to the
largest, and at the largest itself, every row tiles its area, the minimums
hold, and every drag gives a ratio on screen.

```rust
#[test]
fn very_wide_windows_still_tile() {
    let widths = std::iter::successors(Some(3000u32), |w| w.checked_mul(2))
        .chain([u32::MAX - 1, u32::MAX]);
    for w in widths {
        for pane_open in [false, true] {
            let area = compute(w, 800, pane_open).content;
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
