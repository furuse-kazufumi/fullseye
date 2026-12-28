//! `backends_alife.alife_dla`.

use super::ndimage::*;

/// Three-point horizontal OR of the row starting at `base` into `buf`.
/// Pixels outside the picture are not set, so the ends see one neighbour only.
fn row_or(clus: &[bool], width: usize, base: usize, buf: &mut [bool]) {
    for c in 0..width {
        let mut v = clus[base + c];
        if c > 0 {
            v |= clus[base + c - 1];
        }
        if c + 1 < width {
            v |= clus[base + c + 1];
        }
        buf[c] = v;
    }
}

/// True when every pixel is claimed.
fn saturated(clus: &[bool]) -> bool {
    clus.iter().all(|&v| v)
}

pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    let n = height * width;
    if n == 0 {
        return;
    }
    let a = a.max(0.0).min(1.0);
    let b = b.max(0.0).min(1.0);
    let x: Vec<f64> = im.iter().map(|&v| v.max(0.0).min(1.0)).collect();
    let mut mx = 0.0f64;
    for &v in &x {
        if v > mx {
            mx = v;
        }
    }
    if mx <= 1e-9 {
        for o in out.iter_mut() {
            *o = 0.0;
        }
        return;
    }
    let thr = 0.75 * mx;
    let mut clus = vec![false; n];
    let mut any = false;
    for i in 0..n {
        let set = x[i] >= thr;
        clus[i] = set;
        any |= set;
    }
    if !any {
        let mut best = 0usize;
        let mut bv = x[0];
        for i in 1..n {
            if x[i] > bv {
                bv = x[i];
                best = i;
            }
        }
        clus[best] = true;
    }
    if saturated(&clus) {
        for o in out.iter_mut() {
            *o = 1.0;
        }
        return;
    }
    let gens = 1 + (a * 11.0) as usize;
    let mut src = vec![0.0; n];
    let mut bnd = vec![false; n];
    let mut attach = vec![false; n];
    let mut h0 = vec![false; width];
    let mut h1 = vec![false; width];
    let mut h2 = vec![false; width];
    for _ in 0..gens {
        // Mean-field walker concentration: the free space, weighted by brightness.
        for i in 0..n {
            src[i] = if clus[i] { 0.0 } else { 0.2 + 0.8 * x[i] };
        }
        let conc = gaussian_filter(&src, height, width, 1.5, Edge::Nearest);
        // Moore dilation of the cluster, minus the cluster itself.
        for r in 0..height {
            row_or(&clus, width, r.saturating_sub(1) * width, &mut h0);
            row_or(&clus, width, r * width, &mut h1);
            row_or(&clus, width, (r + 1).min(height - 1) * width, &mut h2);
            let base = r * width;
            for c in 0..width {
                bnd[base + c] = (h0[c] || h1[c] || h2[c]) && !clus[base + c];
            }
        }
        let mut hi = f64::NEG_INFINITY;
        let mut lo = f64::INFINITY;
        let mut any_bnd = false;
        for i in 0..n {
            if bnd[i] {
                any_bnd = true;
                let v = conc[i];
                if v > hi {
                    hi = v;
                }
                if v < lo {
                    lo = v;
                }
            }
        }
        if !any_bnd {
            break;
        }
        let tau = lo + b * (hi - lo);
        let mut any_attach = false;
        for i in 0..n {
            let hit = bnd[i] && conc[i] >= tau - 1e-12;
            attach[i] = hit;
            any_attach |= hit;
        }
        if !any_attach {
            for i in 0..n {
                attach[i] = bnd[i] && conc[i] >= hi - 1e-12;
            }
        }
        for i in 0..n {
            if attach[i] {
                clus[i] = true;
            }
        }
        if saturated(&clus) {
            break;
        }
    }
    for (o, &c) in out.iter_mut().zip(clus.iter()) {
        *o = if c { 1.0 } else { 0.0 };
    }
}
