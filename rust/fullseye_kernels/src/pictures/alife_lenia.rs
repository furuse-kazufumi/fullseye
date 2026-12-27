//! `backends_alife2.alife_lenia`.

use super::ndimage::*;

/// Shell constants of the Lenia-style kernel.
const SHELL_MU: f64 = 0.5;
const SHELL_SIGMA: f64 = 0.15;
const EPS: f64 = 1e-12;

/// `alife_lenia`: a few steps of a ring-shaped growth rule with a wrapping kernel.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    let a = a.clamp(0.0, 1.0);
    let b = b.clamp(0.0, 1.0);
    let n = height * width;

    // Nothing to convolve over: the picture is returned clipped.
    if height < 3 || width < 3 {
        for (o, &v) in out.iter_mut().zip(im.iter()) {
            *o = v.clamp(0.0, 1.0);
        }
        return;
    }

    // _lenia_params
    let mu = 0.08 + 0.25 * a;
    let sigma = 0.03 + 0.05 * a;
    let dt = 0.10 + 0.15 * a;
    let two_sigma_sq = 2.0 * sigma * sigma;
    let steps = 1 + (b * 19.0) as usize;

    // _lenia_radius, then _lenia_kernel (built once, not per pixel).
    let r = (height.min(width) / 4).clamp(2, 6) as i64;
    let r = if r < 1 { 1 } else { r };
    let side = (2 * r + 1) as usize;
    let mut kern = vec![0.0; side * side];
    let mut sum = 0.0;
    let two_shell_sq = 2.0 * SHELL_SIGMA * SHELL_SIGMA;
    let rf = r as f64;
    for i in 0..side {
        let yy = (i as i64 - r) as f64;
        let y2 = yy * yy;
        for j in 0..side {
            let xx = (j as i64 - r) as f64;
            let rr = (y2 + xx * xx).sqrt() / rf;
            let v = if rr <= 1.0 {
                let d = rr - SHELL_MU;
                (-((d * d) / two_shell_sq)).exp()
            } else {
                0.0
            };
            kern[i * side + j] = v;
            sum += v;
        }
    }
    if sum > EPS {
        for v in kern.iter_mut() {
            *v /= sum;
        }
    }

    // u = clip(x, 0, 1), then the time steps with a second buffer.
    let mut u = vec![0.0; n];
    for (v, &x) in u.iter_mut().zip(im.iter()) {
        *v = x.clamp(0.0, 1.0);
    }
    let mut next = vec![0.0; n];
    for _ in 0..steps {
        let pot = convolve(&u, height, width, &kern, side, side, Edge::Wrap);
        for k in 0..n {
            let d = pot[k] - mu;
            let growth = 2.0 * (-((d * d) / two_sigma_sq)).exp() - 1.0;
            next[k] = (u[k] + dt * growth).clamp(0.0, 1.0);
        }
        std::mem::swap(&mut u, &mut next);
    }

    for (o, &v) in out.iter_mut().zip(u.iter()) {
        *o = v.clamp(0.0, 1.0);
    }
}
