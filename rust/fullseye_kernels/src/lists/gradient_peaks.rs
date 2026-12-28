//! `featmatch._orientations`.

const BINS: usize = 36;
const PEAK: f64 = 0.8;

pub(super) fn kernel(
    im: &[f64],
    height: usize,
    width: usize,
    y: usize,
    x: usize,
    sigma: f64,
    out: &mut [f64],
) {
    for o in out.iter_mut() {
        *o = 0.0;
    }
    let h = height as isize;
    let w = width as isize;
    if h < 3 || w < 3 {
        return;
    }
    let rad = (3.0 * 1.5 * sigma).round_ties_even() as i64 as isize;
    let yi = y as isize;
    let xi = x as isize;
    let y0 = (yi - rad).max(1);
    let y1 = (h - 2).min(yi + rad);
    let x0 = (xi - rad).max(1);
    let x1 = (w - 2).min(xi + rad);
    if y1 <= y0 || x1 <= x0 {
        return;
    }
    let nh = (y1 - y0 + 1) as usize;
    let nw = (x1 - x0 + 1) as usize;
    let s = 1.5 * sigma;
    let denom = 2.0 * (s * s);
    let rad2 = (rad * rad) as f64;
    let two_pi = 2.0 * std::f64::consts::PI;
    let bins = BINS as f64;
    let nbins = BINS as i64;

    // The Gaussian weight separates into a row factor and a column factor.
    let mut wr = vec![0.0f64; nh];
    let mut dy2 = vec![0.0f64; nh];
    for i in 0..nh {
        let d = (y0 + i as isize - yi) as f64;
        dy2[i] = d * d;
        wr[i] = (-dy2[i] / denom).exp();
    }
    let mut wc = vec![0.0f64; nw];
    let mut dx2 = vec![0.0f64; nw];
    for j in 0..nw {
        let d = (x0 + j as isize - xi) as f64;
        dx2[j] = d * d;
        wc[j] = (-dx2[j] / denom).exp();
    }

    let mut hist = vec![0.0f64; BINS];
    for i in 0..nh {
        let r = y0 + i as isize;
        let up = ((r - 1) * w) as usize;
        let mid = (r * w) as usize;
        let down = ((r + 1) * w) as usize;
        let wrv = wr[i];
        let dyv = dy2[i];
        for j in 0..nw {
            let c = (x0 + j as isize) as usize;
            // central differences: gx = p[c+1] - p[c-1], gy = p[r+1] - p[r-1]
            let gx = im[mid + c + 1] - im[mid + c - 1];
            let gy = im[down + c] - im[up + c];
            let d2 = dyv + dx2[j];
            let mag = gx.hypot(gy) * (wrv * wc[j]) * if d2 <= rad2 { 1.0 } else { 0.0 };
            let ang = gy.atan2(gx).rem_euclid(two_pi);
            let mut b = (ang / two_pi * bins).floor() as i64;
            b %= nbins;
            hist[b as usize] += mag;
        }
    }

    // [1, 4, 6, 4, 1] smoothing with wrap-around, kept in the same order as the Python sum.
    let mut sm = vec![0.0f64; BINS];
    for i in 0..BINS {
        let a = hist[(i + BINS - 2) % BINS];
        let b = hist[(i + 2) % BINS];
        let c = hist[(i + BINS - 1) % BINS];
        let d = hist[(i + 1) % BINS];
        let e = hist[i];
        sm[i] = (a + b) / 16.0 + (c + d) * 4.0 / 16.0 + e * 6.0 / 16.0;
    }

    let mut mx = sm[0];
    for v in sm.iter().skip(1) {
        if *v > mx {
            mx = *v;
        }
    }
    if mx <= 0.0 {
        return;
    }

    let mut n = 0usize;
    for k in 0..BINS {
        let hk = sm[k];
        let l = sm[(k + BINS - 1) % BINS];
        let r = sm[(k + 1) % BINS];
        if hk > l && hk > r && hk >= PEAK * mx {
            let d = 0.5 * (l - r) / (l - 2.0 * hk + r);
            let ang = ((k as f64 + 0.5 + d) / bins * two_pi).rem_euclid(two_pi);
            if n + 1 < out.len() {
                out[1 + n] = ang;
            }
            n += 1;
        }
    }
    out[0] = n as f64;
}
