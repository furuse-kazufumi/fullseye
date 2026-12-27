//! `contours_xld.test_xld_point`.

/// One value per contour: 1.0 when the point (`row`, `col`) lies inside that contour,
/// 0.0 otherwise. `points` holds the row/column of every point of every contour,
/// one contour after the other; `sizes` counts the points of each contour.
pub(super) fn kernel(points: &[f64], sizes: &[i64], row: f64, col: f64, out: &mut [f64]) {
    let mut off = 0usize;
    for (k, &sz) in sizes.iter().enumerate() {
        let n = if sz > 0 { sz as usize } else { 0usize };
        let end = off + 2 * n;
        let mut value = 0.0;
        if n >= 3 && closing_point_repeated(&points[off..end]) {
            // Ray casting: count the crossings of the horizontal ray to the right.
            let mut inside = false;
            let mut j = n - 1;
            for i in 0..n {
                let ri = points[off + 2 * i];
                let ci = points[off + 2 * i + 1];
                let rj = points[off + 2 * j];
                let cj = points[off + 2 * j + 1];
                if (ci > col) != (cj > col) && row < (rj - ri) * (col - ci) / (cj - ci) + ri {
                    inside = !inside;
                }
                j = i;
            }
            if inside {
                value = 1.0;
            }
        }
        out[k] = value;
        off = end;
    }
}

/// `_closing_point_repeated`: true when the contour closes on itself, i.e. its first
/// and last point coincide (gap == 0.0) or the gap is tiny compared to the contour.
fn closing_point_repeated(p: &[f64]) -> bool {
    let n = p.len() / 2;
    if n < 2 {
        return false;
    }
    let r0 = p[0];
    let c0 = p[1];
    let rl = p[2 * (n - 1)];
    let cl = p[2 * (n - 1) + 1];
    let gap = (r0 - rl).abs().max((c0 - cl).abs());
    if gap == 0.0 {
        return true;
    }
    let r1 = p[2];
    let c1 = p[3];
    let r2 = p[2 * (n - 2)];
    let c2 = p[2 * (n - 2) + 1];
    let edge_scale = (r1 - r0)
        .abs()
        .max((c1 - c0).abs())
        .max((rl - r2).abs())
        .max((cl - c2).abs());
    // np.ptp of each column: max - min, computed once per contour.
    let mut rmin = f64::INFINITY;
    let mut rmax = f64::NEG_INFINITY;
    let mut cmin = f64::INFINITY;
    let mut cmax = f64::NEG_INFINITY;
    for i in 0..n {
        let r = p[2 * i];
        let c = p[2 * i + 1];
        if r < rmin {
            rmin = r;
        }
        if r > rmax {
            rmax = r;
        }
        if c < cmin {
            cmin = c;
        }
        if c > cmax {
            cmax = c;
        }
    }
    let extent = (rmax - rmin).max(cmax - cmin);
    gap <= 1e-6 * edge_scale.max(extent)
}
