//! From PDF page space (points, origin bottom left, unrotated) to the displayed page (points,
//! origin top left).

/// A box as `[x0, y0, x1, y1]`.
pub(crate) type Rect = [f32; 4];

/// The affine map of one page. `PDFium` gives it: rotation, crop box and origin are all in it.
#[derive(Debug, Clone, Copy, PartialEq)]
pub(crate) struct PageTransform {
    origin: (f32, f32),
    x_step: (f32, f32),
    y_step: (f32, f32),
}

impl PageTransform {
    /// The map that sends the page-space points `(0, 0)`, `(span, 0)` and `(0, span)` to `origin`,
    /// `x_end` and `y_end` on the displayed page.
    pub(crate) fn from_reference(
        origin: (f32, f32),
        x_end: (f32, f32),
        y_end: (f32, f32),
        span: f32,
    ) -> Self {
        let step = |end: (f32, f32)| ((end.0 - origin.0) / span, (end.1 - origin.1) / span);
        Self {
            origin,
            x_step: step(x_end),
            y_step: step(y_end),
        }
    }

    fn point(&self, x: f32, y: f32) -> (f32, f32) {
        (
            self.origin.0 + x * self.x_step.0 + y * self.y_step.0,
            self.origin.1 + x * self.x_step.1 + y * self.y_step.1,
        )
    }

    /// The displayed box of a page-space box. Pages turn by quarters, so two corners are enough.
    pub(crate) fn rect(&self, left: f32, bottom: f32, right: f32, top: f32) -> Rect {
        let (a, b) = (self.point(left, bottom), self.point(right, top));
        [a.0.min(b.0), a.1.min(b.1), a.0.max(b.0), a.1.max(b.1)]
    }
}

#[cfg(test)]
mod tests {
    use super::PageTransform;

    fn close(a: [f32; 4], b: [f32; 4]) -> bool {
        a.iter().zip(b).all(|(a, b)| (a - b).abs() < 0.01)
    }

    #[test]
    fn an_upright_page_flips_the_vertical_axis() {
        // An 800 point high page: page (0, 0) is its bottom left corner.
        let map = PageTransform::from_reference((0.0, 800.0), (100.0, 800.0), (0.0, 700.0), 100.0);

        let shown = map.rect(72.0, 760.0, 144.0, 772.0);

        assert!(close(shown, [72.0, 28.0, 144.0, 40.0]), "{shown:?}");
    }

    #[test]
    fn a_page_turned_by_90_degrees_swaps_the_axes() {
        // Rotate 90: page x runs down the display and page y runs to the right.
        let map = PageTransform::from_reference((0.0, 0.0), (0.0, 100.0), (100.0, 0.0), 100.0);

        let shown = map.rect(72.0, 500.0, 172.0, 512.0);

        assert!(close(shown, [500.0, 72.0, 512.0, 172.0]), "{shown:?}");
    }
}
