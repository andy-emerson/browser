//! Where each view sits in the window.
//!
//! A pure function of the window size, so it can be tested without a window.
//! Coordinates are logical pixels with the origin at the window's top left.

/// Height of the navigation bar.
pub const BAR_HEIGHT: u32 = 44;

/// The smallest window the layout is designed for.
pub const MIN_WIDTH: u32 = 480;
pub const MIN_HEIGHT: u32 = 320;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Rect {
    pub x: u32,
    pub y: u32,
    pub width: u32,
    pub height: u32,
}

/// Width of the menu pane when open.
pub const PANE_WIDTH: u32 = 260;

/// Rectangles for every view in the window.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Layout {
    /// The trusted chrome view holding the navigation bar.
    pub bar: Rect,
    /// The menu pane, or `None` when it is closed: then it takes no space
    /// and leaves nothing on screen (D14).
    pub pane: Option<Rect>,
    /// Where the shown entry (a page or a terminal) goes.
    pub content: Rect,
}

/// Lays out the window. Sizes below the minimum are treated as the minimum,
/// so no view ever gets a zero or negative size.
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bar_spans_the_top_and_content_fills_the_rest() {
        for (w, h) in [(1200, 800), (1920, 1080), (800, 600)] {
            let l = compute(w, h, false);
            assert_eq!(l.bar, Rect { x: 0, y: 0, width: w, height: BAR_HEIGHT });
            assert_eq!(l.content, Rect { x: 0, y: BAR_HEIGHT, width: w, height: h - BAR_HEIGHT });
        }
    }

    #[test]
    fn views_never_overlap_and_cover_the_window() {
        let l = compute(1024, 768, false);
        assert_eq!(l.bar.y + l.bar.height, l.content.y);
        assert_eq!(l.bar.height + l.content.height, 768);
    }

    #[test]
    fn the_open_pane_sits_left_of_the_content() {
        let l = compute(1200, 800, true);
        assert_eq!(l.pane, Some(Rect { x: 0, y: BAR_HEIGHT, width: PANE_WIDTH, height: 800 - BAR_HEIGHT }));
        assert_eq!(l.content, Rect { x: PANE_WIDTH, y: BAR_HEIGHT, width: 1200 - PANE_WIDTH, height: 800 - BAR_HEIGHT });
        assert_eq!(l.bar.width, 1200);
    }

    #[test]
    fn the_closed_pane_takes_no_space() {
        let l = compute(1200, 800, false);
        assert_eq!(l.pane, None);
        assert_eq!(l.content.x, 0);
        assert_eq!(l.content.width, 1200);
    }

    #[test]
    fn the_pane_leaves_room_at_the_minimum_width() {
        let l = compute(MIN_WIDTH, MIN_HEIGHT, true);
        assert!(l.content.width >= 200);
        assert_eq!(l.pane.unwrap().width + l.content.width, MIN_WIDTH);
    }

    #[test]
    fn the_minimum_size_lays_out_exactly() {
        let l = compute(MIN_WIDTH, MIN_HEIGHT, false);
        assert_eq!(l.bar, Rect { x: 0, y: 0, width: MIN_WIDTH, height: BAR_HEIGHT });
        assert_eq!(l.content, Rect { x: 0, y: BAR_HEIGHT, width: MIN_WIDTH, height: MIN_HEIGHT - BAR_HEIGHT });
    }

    #[test]
    fn tiny_windows_are_clamped_to_the_minimum() {
        let l = compute(10, 10, false);
        assert_eq!(l.bar.width, MIN_WIDTH);
        assert_eq!(l.content.height, MIN_HEIGHT - BAR_HEIGHT);
        let l = compute(0, 0, false);
        assert!(l.content.height > 0 && l.content.width > 0);
    }
}
