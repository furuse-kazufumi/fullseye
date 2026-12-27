//! `backends_filters2.f2_shock`.

/// Python's `round` on a float: halves go to the even neighbour.
fn py_round(x: f64) -> i64 {
    let floor = x.floor();
    let frac = x - floor;
    if frac > 0.5 {
        (floor + 1.0) as i64
    } else if frac < 0.5 {
        floor as i64
    } else if (floor as i64) % 2 == 0 {
        floor as i64
    } else {
        (floor + 1.0) as i64
    }
}

/// Shock filter: `1 + round(a * 9)` steps of
/// `x = where(lap < 0, dilate(x), where(lap > 0, erode(x), x))`,
/// then a clip to 0..1.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    let _ = b;
    let n = height * width;
    // _img: nan_to_num (nothing to do, the input is finite) and clip to 0..1.
    let mut old: Vec<f64> = im.iter().map(|&x| x.max(0.0).min(1.0)).collect();
    if n < 4 {
        for (o, &x) in out.iter_mut().zip(old.iter()) {
            *o = x;
        }
        return;
    }
    let steps = 1 + py_round(a * 9.0);

    // The 3 x 3 window of every pixel, computed once and not per step.
    let mut uprow = vec![0usize; height];
    let mut downrow = vec![0usize; height];
    for r in 0..height {
        uprow[r] = r.saturating_sub(1);
        downrow[r] = (r + 1).min(height - 1);
    }
    let mut leftc = vec![0usize; width];
    let mut rightc = vec![0usize; width];
    for c in 0..width {
        leftc[c] = c.saturating_sub(1);
        rightc[c] = (c + 1).min(width - 1);
    }

    let mut new = vec![0.0; n];
    for _ in 0..steps {
        for r in 0..height {
            let here = r * width;
            let up = uprow[r] * width;
            let down = downrow[r] * width;
            for c in 0..width {
                let l = leftc[c];
                let rt = rightc[c];
                let s = old[here + c];
                // ndimage.laplace with Edge::Reflect: vertical first, then horizontal.
                let lap = (old[up + c] + old[down + c] - 2.0 * s)
                    + (old[here + l] + old[here + rt] - 2.0 * s);
                let u0 = old[up + l];
                let u1 = old[up + c];
                let u2 = old[up + rt];
                let m0 = old[here + l];
                let m2 = old[here + rt];
                let d0 = old[down + l];
                let d1 = old[down + c];
                let d2 = old[down + rt];
                let dil = u0
                    .max(u1)
                    .max(u2)
                    .max(m0)
                    .max(s)
                    .max(m2)
                    .max(d0)
                    .max(d1)
                    .max(d2);
                let ero = u0
                    .min(u1)
                    .min(u2)
                    .min(m0)
                    .min(s)
                    .min(m2)
                    .min(d0)
                    .min(d1)
                    .min(d2);
                new[here + c] = if lap < 0.0 {
                    dil
                } else if lap > 0.0 {
                    ero
                } else {
                    s
                };
            }
        }
        std::mem::swap(&mut old, &mut new);
    }
    for (o, &x) in out.iter_mut().zip(old.iter()) {
        *o = x.max(0.0).min(1.0);
    }
}
