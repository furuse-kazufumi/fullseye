//! `backends_aug.aug_rolling_shutter`.

use super::ndimage::*;

/// Rolling-shutter warp: every row is shifted horizontally by an amount that grows
/// linearly from -max_shift/2 to +max_shift/2 (direction given by `b`), sampled with
/// bilinear interpolation and mirrored borders.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    // _k: clamp the knobs into 0..1
    let a = a.clamp(0.0, 1.0);
    let b = b.clamp(0.0, 1.0);

    // Too small a picture or no shift at all: the picture passes through unchanged.
    if height < 2 || width < 2 || a <= 1e-9 {
        for (o, x) in out.iter_mut().zip(im) {
            *o = x.max(0.0).min(1.0);
        }
        return;
    }

    let max_shift = 0.25 * width as f64 * a;
    let sign = if b < 0.5 { 1.0 } else { -1.0 };
    let sm = sign * max_shift; // sign * max_shift, computed once
    let hm1 = (height - 1) as f64;

    // Per-row shift: sign * max_shift * (r / (H - 1) - 0.5)
    let mut shifts = vec![0.0; height];
    for r in 0..height {
        let frac = r as f64 / hm1 - 0.5;
        shifts[r] = sm * frac;
    }

    for r in 0..height {
        let row = r as f64;
        let sh = shifts[r];
        let here = r * width;
        for c in 0..width {
            let col = c as f64 - sh;
            let v = sample(im, height, width, row, col, Edge::Reflect);
            out[here + c] = v.max(0.0).min(1.0);
        }
    }
}
