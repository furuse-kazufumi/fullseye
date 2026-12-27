//! `laneops._polyline_self_intersects`.

/// True (1.0) when the polyline given by `points` (x, y pairs) crosses itself.
///
/// Mirrors the Python reference: for every pair of non-adjacent segments the two
/// 2-D cross products are formed exactly as `cross2` does it, and the test is
/// `ab_c * ab_d <= 0.0 and cd_a * cd_b <= 0.0`.
pub(super) fn kernel(points: &[f64], out: &mut [f64]) {
    let n = points.len() / 2;
    // range(len(p) - 1) in Python: empty when there are 0 or 1 points.
    let outer = n.saturating_sub(1);
    let mut hit = false;
    'outer: for i in 0..outer {
        let ax = points[2 * i];
        let ay = points[2 * i + 1];
        let bx = points[2 * i + 2];
        let by = points[2 * i + 3];
        // b - a, computed once per segment i.
        let abx = bx - ax;
        let aby = by - ay;
        // range(i + 2, len(p) - 1)
        let end = n.saturating_sub(1);
        for j in (i + 2)..end {
            let cx = points[2 * j];
            let cy = points[2 * j + 1];
            let dx = points[2 * j + 2];
            let dy = points[2 * j + 3];
            // cross2(b - a, c - a) and cross2(b - a, d - a)
            let ab_c = abx * (cy - ay) - aby * (cx - ax);
            let ab_d = abx * (dy - ay) - aby * (dx - ax);
            // d - c
            let cdx = dx - cx;
            let cdy = dy - cy;
            // cross2(d - c, a - c) and cross2(d - c, b - c)
            let cd_a = cdx * (ay - cy) - cdy * (ax - cx);
            let cd_b = cdx * (by - cy) - cdy * (bx - cx);
            if ab_c * ab_d <= 0.0 && cd_a * cd_b <= 0.0 {
                hit = true;
                break 'outer;
            }
        }
    }
    let value = if hit { 1.0 } else { 0.0 };
    for o in out.iter_mut() {
        *o = value;
    }
}
