//! `backends_xldgeom._dp`.

/// Douglas-Peucker style simplification of a polyline given as flat pairs (x, y).
///
/// `out` receives: the number of kept points, then the kept points in order,
/// then -9.0 up to the end of the buffer.
pub(super) fn kernel(pts: &[f64], eps: f64, out: &mut [f64]) -> bool {
    let n = pts.len() / 2;
    let mut keep = vec![false; n];

    if n < 3 {
        for f in keep.iter_mut() {
            *f = true;
        }
    } else {
        keep[0] = true;
        keep[n - 1] = true;
        let mut stack: Vec<(usize, usize)> = Vec::new();
        stack.push((0, n - 1));
        while let Some((i, j)) = stack.pop() {
            let Some((d, idx)) = max_perp(pts, i, j) else {
                return false;
            };
            if d != 0.0 && (d - eps).abs() <= 2.3e-10 * d {
                return false;
            }
            if d > eps {
                keep[idx] = true;
                stack.push((i, idx));
                stack.push((idx, j));
            }
        }
    }

    let mut m = 0usize;
    for f in keep.iter() {
        if *f {
            m += 1;
        }
    }

    if out.is_empty() {
        return true;
    }
    out[0] = m as f64;
    let mut o = 1usize;
    for k in 0..n {
        if keep[k] {
            if o + 1 < out.len() {
                out[o] = pts[2 * k];
                out[o + 1] = pts[2 * k + 1];
                o += 2;
            } else {
                break;
            }
        }
    }
    for x in out.iter_mut().skip(o) {
        *x = -9.0;
    }
    true
}

/// The point between `i` and `j` farthest from their line, the first of equal ones. None: rounding decides which.
fn max_perp(pts: &[f64], i: usize, j: usize) -> Option<(f64, usize)> {
    if j <= i + 1 {
        return Some((-1.0, i));
    }
    let (px, py) = (pts[2 * i], pts[2 * i + 1]);
    let (sx, sy) = (pts[2 * j] - px, pts[2 * j + 1] - py);
    let length = sx.hypot(sy);
    let size = |k: usize| {
        let (wx, wy) = (pts[2 * k] - px, pts[2 * k + 1] - py);
        if length == 0.0 {
            wx.hypot(wy)
        } else {
            (sx * wy - sy * wx).abs()
        }
    };
    let (mut best, mut place) = (size(i + 1), i + 1);
    for k in i + 2..j {
        let d = size(k);
        if d > best {
            (best, place) = (d, k);
        }
    }
    let equal = |d: f64| (length == 0.0 || d != best) && (d - best).abs() <= 2.3e-10 * best;
    if best > 0.0 && (i + 1..j).any(|k| k != place && equal(size(k))) {
        return None;
    }
    Some((if length == 0.0 { best } else { best / length }, place))
}
