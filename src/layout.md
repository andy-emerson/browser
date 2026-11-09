# Layout: where each view sits in the window

The window holds several web views: the navigation bar across the top, and
below it the menu pane and the shown entry (a page or a terminal), side by
side. This module decides the rectangle each of them gets. `main.rs` asks for
a layout whenever the window is resized or the pane opens or closes, and
moves the views to match.

Layout is a pure function of three inputs: the window's width, its height, and
whether the menu pane is open. Nothing here touches a window or a view, so the
geometry can be tested without starting one (the tests are in
`layout.tests.md`).

All coordinates are logical pixels, with the origin at the window's top left.
The views are placed in logical pixels too (`views.rs` hands them to wry as
logical sizes), so the scale factor of a high-density screen never enters
here.

## The fixed sizes

The navigation bar runs across the top of the window at a fixed height. This
number must agree with the height the bar's own page gives itself (the `nav`
rule in `assets/chrome/index.html`, also 44px); if the two drift apart, the
bar's view either clips the bar or shows a strip of empty view below it.

```rust
pub const BAR_HEIGHT: u32 = 44;
```

The layout is designed for windows no smaller than 480 by 320. `main.rs` gives
the window this as its minimum size, so in normal use the layout never sees a
smaller one; `compute` still guards against it, below.

```rust
pub const MIN_WIDTH: u32 = 480;
pub const MIN_HEIGHT: u32 = 320;
```

## Rectangles

A rectangle is a position and a size. Unsigned integers are enough: every view
sits inside the window, so nothing is ever placed at a negative coordinate, and
a size can't be negative.

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Rect {
    pub x: u32,
    pub y: u32,
    pub width: u32,
    pub height: u32,
}
```

## The menu pane

When open, the menu pane is a fixed-width column on the left, below the bar.
Its width is fixed: it doesn't grow with the window, so a wider window gives
all its extra width to the content.

```rust
pub const PANE_WIDTH: u32 = 260;
```

## The layout

A layout holds one rectangle per view:

- `bar`: the navigation bar, a trusted view.
- `pane`: the menu pane, or `None` when it is closed. A closed pane takes no
  space and leaves no edge or strip on screen (D14), so there is no rectangle
  to give it; the caller hides the pane's view instead.
- `content`: where the shown entry goes. Only one entry is shown at a time, so
  one rectangle serves pages and terminals alike. Hidden entries are not laid
  out here; `main.rs` moves them off the window.

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Layout {
    pub bar: Rect,
    pub pane: Option<Rect>,
    pub content: Rect,
}
```

## Computing it

The bar spans the full width at the top. Everything below the bar is split
between the pane, if open, and the content, which takes all that remains.
So the views never overlap, and together they cover the window exactly:
the bar's height plus the content's height is the window's height, and the
pane's width plus the content's width is the window's width.

A window smaller than the minimum is laid out as if it were the minimum. The
views then extend past the window's edge and are clipped, which is better than
the alternative: the subtractions below would otherwise underflow, and the
content view could be given a zero size. This relies on the minimum being
larger than the fixed sizes it is reduced by: `MIN_HEIGHT` must exceed
`BAR_HEIGHT`, and `MIN_WIDTH` must exceed `PANE_WIDTH` with room to spare
for a usable page (220 pixels at the minimum width).

```rust
pub fn compute(window_width: u32, window_height: u32, pane_open: bool) -> Layout {
    let width = window_width.max(MIN_WIDTH);
    let height = window_height.max(MIN_HEIGHT);
    let below = height - BAR_HEIGHT;
    let pane_width = if pane_open { PANE_WIDTH } else { 0 };
    Layout {
        bar: Rect { x: 0, y: 0, width, height: BAR_HEIGHT },
        pane: pane_open.then_some(Rect { x: 0, y: BAR_HEIGHT, width: PANE_WIDTH, height: below }),
        content: Rect { x: pane_width, y: BAR_HEIGHT, width: width - pane_width, height: below },
    }
}
```

## Rows: one page, two pages, or none

A selected row shows one page full width, or two pages side by side with left
on the left (D37). With no row selected there are no content views, and the
empty view shows (D54). Between the two pages of a split is the divider, a
thin native strip that the user drags (D39; spike T3).

```rust
pub const DIVIDER_WIDTH: u32 = 6;
pub const MIN_PAGE_WIDTH: u32 = 200;
```

What the content area holds. A split's `ratio` is the left page's share of
the width the two pages have between them (the area less the divider). It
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

An arrangement is a layout with the content area divided for what it holds.
`bar` and `pane` are as in `Layout`, and `area` is `Layout`'s `content`: the
whole content area, where the empty view shows when nothing is selected.
`left`, `divider` and `right` are the views placed in it: `left` alone for a
single page, all three for a split, and none for no row.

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

`arrange` takes the bar, pane and area from `compute`, then places the views
in the area. A split rounds the left page's share to whole pixels and gives
the right page the rest, so the views tile the area with no pixel lost, and
neither page narrows as the window widens. The left page is clamped so both
pages keep `MIN_PAGE_WIDTH`; the float-to-integer cast saturates (NaN becomes
0, infinities the ends), so every ratio lands somewhere in range. An area too
narrow for two minimum pages is split equally instead.

```rust
pub fn arrange(window_width: u32, window_height: u32, pane_open: bool, content: Content) -> Arrangement {
    let l = compute(window_width, window_height, pane_open);
    let area = l.content;
    let page = |x, width| Rect { x, width, ..area };
    let (left, divider, right) = match content {
        Content::None => (None, None, None),
        Content::Single => (Some(area), None, None),
        Content::Split { ratio } => {
            let available = area.width - DIVIDER_WIDTH;
            let left = if available < 2 * MIN_PAGE_WIDTH {
                available / 2
            } else {
                ((ratio * available as f64).round() as u32).clamp(MIN_PAGE_WIDTH, available - MIN_PAGE_WIDTH)
            };
            let divider_x = area.x + left;
            (
                Some(page(area.x, left)),
                Some(page(divider_x, DIVIDER_WIDTH)),
                Some(page(divider_x + DIVIDER_WIDTH, available - left)),
            )
        }
    };
    Arrangement { bar: l.bar, pane: l.pane, area, left, divider, right }
}
```

`ratio_at` turns a drag into a ratio: given the pointer's x in window
coordinates, the ratio whose split centres the divider on it. The left page
would end half a divider left of x, and its share of the available width is
the ratio. That share is clamped to the range the minimum widths allow here,
from a minimum left page to a minimum right page, so the ratio kept is the one
on screen; an infinite or huge x gives an end of the range. An area too narrow
for two minimum pages has no range and is split equally whatever the ratio,
so it gets 0.5, as does a NaN x. The height plays no part, so any is passed
to `compute`.

```rust
pub fn ratio_at(window_width: u32, pane_open: bool, x: f64) -> f64 {
    let area = compute(window_width, 0, pane_open).content;
    let available = area.width - DIVIDER_WIDTH;
    if available < 2 * MIN_PAGE_WIDTH || x.is_nan() {
        return 0.5;
    }
    let (available, min) = (available as f64, MIN_PAGE_WIDTH as f64);
    let left = x - area.x as f64 - DIVIDER_WIDTH as f64 / 2.0;
    (left / available).clamp(min / available, (available - min) / available)
}
```
