//! `backends_deform.deform_ffd`.

use super::ndimage::*;

/// The four cubic B-spline weights of `u` (the fractional part of a coordinate).
fn weights(u: f64) -> [f64; 4] {
    let u2 = u * u;
    let u3 = u2 * u;
    [
        (1.0 - 3.0 * u + 3.0 * u2 - u3) / 6.0,
        (4.0 - 6.0 * u2 + 3.0 * u3) / 6.0,
        (1.0 + 3.0 * u + 3.0 * u2 - 3.0 * u3) / 6.0,
        u3 / 6.0,
    ]
}

/// `nan_to_num` followed by `clip(0, 1)`, as `_knob` does.
fn knob(t: f64) -> f64 {
    if t.is_nan() {
        0.0
    } else if t.is_infinite() {
        if t > 0.0 {
            1.0
        } else {
            0.0
        }
    } else {
        t.clamp(0.0, 1.0)
    }
}

/// A free-form deformation: a smooth sine/cosine control lattice displaces every pixel,
/// the picture is then bilinearly resampled at the displaced positions (reflected border).
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    let a = knob(a);
    let b = knob(b);
    let (h, w) = (height, width);
    if h < 2 || w < 2 {
        for (o, x) in out.iter_mut().zip(im.iter()) {
            *o = x.clamp(0.0, 1.0);
        }
        return;
    }
    let ny = 2 + (b * 6.0) as usize;
    let nx = 2 + (b * 6.0) as usize;
    let sy = (h as f64 - 1.0) / ny as f64;
    let sx = (w as f64 - 1.0) / nx as f64;
    let amp = 0.45 * a * sy.min(sx);
    let two_pi = 2.0 * std::f64::consts::PI;
    // phi[:, :, 0] varies only with the column, phi[:, :, 1] only with the row.
    let mut phi0 = vec![0.0; nx + 3];
    let mut phi1 = vec![0.0; ny + 3];
    for j in 0..nx + 3 {
        phi0[j] = amp * (two_pi * ((j as f64 - 1.0) / nx as f64)).sin();
    }
    for i in 0..ny + 3 {
        phi1[i] = amp * (two_pi * ((i as f64 - 1.0) / ny as f64)).cos();
    }
    // Cell index and B-spline weights along each axis, computed once per line.
    let mut by = vec![0.0; 4 * h];
    let mut iy = vec![0usize; h];
    for r in 0..h {
        let t = r as f64 / sy;
        let i = (t.floor() as i64).clamp(0, (ny - 1) as i64) as usize;
        iy[r] = i;
        let wts = weights(t - i as f64);
        for l in 0..4 {
            by[l * h + r] = wts[l];
        }
    }
    let mut bx = vec![0.0; 4 * w];
    let mut jx = vec![0usize; w];
    for c in 0..w {
        let t = c as f64 / sx;
        let j = (t.floor() as i64).clamp(0, (nx - 1) as i64) as usize;
        jx[c] = j;
        let wts = weights(t - j as f64);
        for m in 0..4 {
            bx[m * w + c] = wts[m];
        }
    }
    // The displacement field, accumulated in the order of the Python loops.
    let mut field0 = vec![0.0; h * w];
    let mut field1 = vec![0.0; h * w];
    for r in 0..h {
        let base = r * w;
        let ir = iy[r];
        for l in 0..4 {
            let bl = by[l * h + r];
            let p1 = phi1[ir + l];
            for m in 0..4 {
                for c in 0..w {
                    let wgt = bl * bx[m * w + c];
                    field0[base + c] += wgt * phi0[jx[c] + m];
                    field1[base + c] += wgt * p1;
                }
            }
        }
    }
    // Bilinear resampling at the displaced positions, then clip to 0..1.
    for r in 0..h {
        let base = r * w;
        for c in 0..w {
            let k = base + c;
            let row = r as f64 + field0[k];
            let col = c as f64 + field1[k];
            out[k] = sample(im, h, w, row, col, Edge::Reflect).clamp(0.0, 1.0);
        }
    }
}
