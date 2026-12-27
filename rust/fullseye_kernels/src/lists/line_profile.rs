//! `backends_measure1d._sample`.

use crate::pictures::ndimage::*;

pub(super) fn kernel(
    im: &[f64],
    height: usize,
    width: usize,
    a: f64,
    offset01: f64,
    band: f64,
    out: &mut [f64],
) {
    for o in out.iter_mut() {
        *o = 0.0;
    }
    if height == 0 || width == 0 {
        return;
    }

    // theta, the unit direction d = (dr, dc) and its perpendicular n = (nr, nc).
    let theta = a.clamp(0.0, 1.0) * std::f64::consts::PI;
    let (dr, dc) = (theta.sin(), theta.cos());
    let (nr, nc) = (-theta.cos(), theta.sin());

    // Middle of the picture, pushed sideways by `offset01`.
    let extent = ((height - 1).min(width - 1)) as f64;
    let shift = (offset01.clamp(0.0, 1.0) - 0.5) * extent;
    let c0r = (height - 1) as f64 / 2.0 + shift * nr;
    let c0c = (width - 1) as f64 / 2.0 + shift * nc;

    // _clip_line: the part of the line that lies inside the picture.
    let mut tmin = f64::NEG_INFINITY;
    let mut tmax = f64::INFINITY;
    let mut alive = true;
    for &(pos, dd, hi) in &[
        (c0r, dr, (height - 1) as f64),
        (c0c, dc, (width - 1) as f64),
    ] {
        if dd.abs() < 1e-12 {
            if pos < 0.0 || pos > hi {
                alive = false;
                break;
            }
        } else {
            let t0 = (0.0 - pos) / dd;
            let t1 = (hi - pos) / dd;
            let (lo, hh) = if t0 <= t1 { (t0, t1) } else { (t1, t0) };
            tmin = tmin.max(lo);
            tmax = tmax.min(hh);
        }
    }
    if !alive || !tmin.is_finite() || !tmax.is_finite() || tmax <= tmin {
        return;
    }
    let length = tmax - tmin;
    if (length - 2.0).abs() < 1e-9 || (length.fract() - 0.5).abs() < 1e-9 {
        // rounding decides the number of samples
        out[0] = f64::NAN;
        return;
    }
    if length < 2.0 {
        return;
    }

    // Sample places; the last one is exactly tmax, as np.linspace makes it.
    let n = std::cmp::max(2, length.round_ties_even() as i64 + 1) as usize;
    let ds = length / (n - 1) as f64;
    let mut ts = vec![0.0; n];
    for i in 0..n {
        ts[i] = if i + 1 == n {
            tmin + length
        } else {
            tmin + i as f64 * ds
        };
    }

    let mut prof = vec![0.0; n];
    if band <= 0.0 {
        for i in 0..n {
            prof[i] = sample(
                im,
                height,
                width,
                c0r + ts[i] * dr,
                c0c + ts[i] * dc,
                Edge::Nearest,
            );
        }
    } else {
        let count = 2 * std::cmp::max(1, band.round_ties_even() as i64 as usize) + 1;
        let step = (2.0 * band) / (count - 1) as f64;
        let mut acc = vec![0.0; n];
        for j in 0..count {
            let w = if j + 1 == count {
                band
            } else {
                -band + j as f64 * step
            };
            let cr = c0r + w * nr;
            let cc = c0c + w * nc;
            for i in 0..n {
                acc[i] += sample(
                    im,
                    height,
                    width,
                    cr + ts[i] * dr,
                    cc + ts[i] * dc,
                    Edge::Nearest,
                );
            }
        }
        let m = count as f64;
        for i in 0..n {
            prof[i] = acc[i] / m;
        }
    }

    // 1.0, the number of samples, c0 (2), d (2), tmin, ds, the profile, then zeros.
    let head = [1.0, n as f64, c0r, c0c, dr, dc, tmin, ds];
    for (o, v) in out.iter_mut().zip(head.iter()) {
        *o = *v;
    }
    for (o, v) in out.iter_mut().skip(8).zip(prof.iter()) {
        *o = *v;
    }
}
