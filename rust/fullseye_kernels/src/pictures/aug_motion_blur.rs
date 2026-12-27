//! `backends_aug.aug_motion_blur`.

use super::ndimage::*;

/// Python's `round`: a tie goes to the even neighbour.
fn py_round(x: f64) -> i64 {
    let floor = x.floor();
    let frac = x - floor;
    if frac > 0.5 {
        (floor + 1.0) as i64
    } else if frac < 0.5 {
        floor as i64
    } else {
        let e = floor as i64;
        if e % 2 == 0 {
            e
        } else {
            e + 1
        }
    }
}

/// `_k`: a knob is a finite number clamped to 0..1, anything else is 0.
fn knob(x: f64) -> f64 {
    if x.is_finite() {
        x.clamp(0.0, 1.0)
    } else {
        0.0
    }
}

/// `_odd`: an odd count, at least 1 and at most `hi`.
fn odd(n: f64, hi: usize) -> usize {
    let mut n = py_round(n).max(1);
    let hi = (hi as i64).max(1);
    if n > hi {
        n = hi;
    }
    if n % 2 == 0 {
        n -= 1;
    }
    n.max(1) as usize
}

/// `_line_kernel`: an L x L kernel holding 1/tot on every pixel of a line through its centre.
fn line_kernel(length: usize, angle_deg: f64) -> Vec<f64> {
    let mut l = length as i64;
    if l % 2 == 0 {
        l -= 1;
    }
    let l = l.max(1) as usize;
    let mut k = vec![0.0; l * l];
    let c = (l / 2) as i64;
    let th = angle_deg * (std::f64::consts::PI / 180.0);
    let dy = -th.sin();
    let dx = th.cos();
    for t in -c..=c {
        let r = py_round(c as f64 + t as f64 * dy);
        let s = py_round(c as f64 + t as f64 * dx);
        if r >= 0 && r < l as i64 && s >= 0 && s < l as i64 {
            k[r as usize * l + s as usize] += 1.0;
        }
    }
    let tot: f64 = k.iter().sum();
    let tot = if tot <= 1e-12 {
        k[c as usize * l + c as usize] = 1.0;
        1.0
    } else {
        tot
    };
    for v in k.iter_mut() {
        *v /= tot;
    }
    k
}

/// Motion blur of a picture with `height` rows and `width` columns.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    let a = knob(a);
    let b = knob(b);
    let l = odd(3.0 + 20.0 * a, height.min(width));
    if l <= 1 {
        for (o, x) in out.iter_mut().zip(im.iter()) {
            *o = x.max(0.0).min(1.0);
        }
        return;
    }
    let k = line_kernel(l, b * 180.0);
    let blurred = convolve(im, height, width, &k, l, l, Edge::Reflect);
    for (o, x) in out.iter_mut().zip(blurred.iter()) {
        *o = x.max(0.0).min(1.0);
    }
}
