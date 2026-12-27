//! `ops._dither_floyd_steinberg`.

/// numpy's `round`: a half goes to the even neighbour.
fn round_half(x: f64) -> f64 {
    x.round_ties_even()
}

/// `_levels(a)` = `1 << (1 + int(round(clip(a, 0, 1) * 7)))`.
fn levels(a: f64) -> usize {
    let n = round_half(a.clamp(0.0, 1.0) * 7.0) as usize;
    1usize << (1 + n)
}

/// Dithers the `height` x `width` picture `im` (row by row) to `levels(a)` levels.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    let _ = b;
    let q = (levels(a) - 1) as f64;
    // x = np.clip(v, 0, 1); out = x.copy()
    for (o, &x) in out.iter_mut().zip(im.iter()) {
        *o = x.clamp(0.0, 1.0);
    }
    for y in 0..height {
        let here = y * width;
        let below = here + width;
        for xi in 0..width {
            let old = out[here + xi];
            let new = round_half(old * q) / q;
            out[here + xi] = new;
            let err = old - new;
            if xi + 1 < width {
                out[here + xi + 1] += err * 0.4375;
            }
            if y + 1 < height {
                if xi > 0 {
                    out[below + xi - 1] += err * 0.1875;
                }
                out[below + xi] += err * 0.3125;
                if xi + 1 < width {
                    out[below + xi + 1] += err * 0.0625;
                }
            }
        }
    }
    for o in out.iter_mut() {
        *o = o.clamp(0.0, 1.0);
    }
}
