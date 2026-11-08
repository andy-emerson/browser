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

/// Rectangles for every view in the window.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Layout {
    /// The trusted chrome view holding the navigation bar.
    pub bar: Rect,
    /// The untrusted content view.
    pub content: Rect,
}

/// Lays out the window. Sizes below the minimum are treated as the minimum,
/// so no view ever gets a zero or negative size.
pub fn compute(window_width: u32, window_height: u32) -> Layout {
    let width = window_width.max(MIN_WIDTH);
    let height = window_height.max(MIN_HEIGHT);
    Layout {
        bar: Rect { x: 0, y: 0, width, height: BAR_HEIGHT },
        content: Rect { x: 0, y: BAR_HEIGHT, width, height: height - BAR_HEIGHT },
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bar_spans_the_top_and_content_fills_the_rest() {
        for (w, h) in [(1200, 800), (1920, 1080), (800, 600)] {
            let l = compute(w, h);
            assert_eq!(l.bar, Rect { x: 0, y: 0, width: w, height: BAR_HEIGHT });
            assert_eq!(l.content, Rect { x: 0, y: BAR_HEIGHT, width: w, height: h - BAR_HEIGHT });
        }
    }

    #[test]
    fn views_never_overlap_and_cover_the_window() {
        let l = compute(1024, 768);
        assert_eq!(l.bar.y + l.bar.height, l.content.y);
        assert_eq!(l.bar.height + l.content.height, 768);
    }

    #[test]
    fn the_minimum_size_lays_out_exactly() {
        let l = compute(MIN_WIDTH, MIN_HEIGHT);
        assert_eq!(l.bar, Rect { x: 0, y: 0, width: MIN_WIDTH, height: BAR_HEIGHT });
        assert_eq!(l.content, Rect { x: 0, y: BAR_HEIGHT, width: MIN_WIDTH, height: MIN_HEIGHT - BAR_HEIGHT });
    }

    #[test]
    fn tiny_windows_are_clamped_to_the_minimum() {
        let l = compute(10, 10);
        assert_eq!(l.bar.width, MIN_WIDTH);
        assert_eq!(l.content.height, MIN_HEIGHT - BAR_HEIGHT);
        let l = compute(0, 0);
        assert!(l.content.height > 0 && l.content.width > 0);
    }
}
