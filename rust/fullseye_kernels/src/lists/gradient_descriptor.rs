//! `featmatch._sift_descriptor`.

const D: f64 = 4.0;
const N: f64 = 8.0;
const MAG_CLIP: f64 = 0.2;
const TWO_PI: f64 = 2.0 * std::f64::consts::PI;

/// Python's `%` on floats: the remainder carries the sign of the divisor.
fn py_mod(x: f64, y: f64) -> f64 {
    let r = x % y;
    if r < 0.0 {
        r + y
    } else {
        r
    }
}

pub(super) fn kernel(
    gimg: &[f64],
    height: usize,
    width: usize,
    y: usize,
    x: usize,
    angle: f64,
    sigma_oct: f64,
    out: &mut [f64],
) {
    let h = height as i64;
    let w = width as i64;
    let hw = 3.0 * sigma_oct;
    let mut rad = (hw * std::f64::consts::SQRT_2 * (D + 1.0) * 0.5).round_ties_even() as i64;
    let lim = (h as f64).hypot(w as f64) as i64;
    if rad > lim {
        rad = lim;
    }
    if rad < 0 {
        // the window is empty, so the histogram stays zero and the norm is zero
        for o in out.iter_mut() {
            *o = 0.0;
        }
        return;
    }
    let cos_t = angle.cos() / hw;
    let sin_t = angle.sin() / hw;
    let side = (2 * rad + 1) as usize;
    let mut hist = vec![0.0_f64; 6 * 6 * 10];
    let mut mags: Vec<f64> = Vec::new();
    let mut drs: Vec<f64> = Vec::new();
    let mut dcs: Vec<f64> = Vec::new();
    let mut dos: Vec<f64> = Vec::new();
    let mut r0s: Vec<i64> = Vec::new();
    let mut c0s: Vec<i64> = Vec::new();
    let mut o0s: Vec<i64> = Vec::new();
    for i in 0..side {
        let yi = i as i64 - rad;
        let py = y as i64 + yi;
        if py <= 0 || py >= h - 1 {
            continue;
        }
        let row = py * w;
        for j in 0..side {
            let xi = j as i64 - rad;
            let px = x as i64 + xi;
            if px <= 0 || px >= w - 1 {
                continue;
            }
            let xf = xi as f64;
            let yf = yi as f64;
            let c_rot = xf * cos_t + yf * sin_t;
            let r_rot = -xf * sin_t + yf * cos_t;
            let rbin = r_rot + D / 2.0 - 0.5;
            let cbin = c_rot + D / 2.0 - 0.5;
            if !(rbin > -1.0 && rbin < D && cbin > -1.0 && cbin < D) {
                continue;
            }
            let gx = gimg[(row + px + 1) as usize] - gimg[(row + px - 1) as usize];
            let gy = gimg[((py + 1) * w + px) as usize] - gimg[((py - 1) * w + px) as usize];
            let wgt = (-(c_rot * c_rot + r_rot * r_rot) / (0.5 * D * D)).exp();
            let ori = py_mod(gy.atan2(gx) - angle, TWO_PI);
            let obin = ori / TWO_PI * N;
            let rr = rbin.floor() as i64;
            let cc = cbin.floor() as i64;
            let oo = obin.floor() as i64;
            mags.push(gx.hypot(gy) * wgt);
            drs.push(rbin - rr as f64);
            dcs.push(cbin - cc as f64);
            dos.push(obin - oo as f64);
            r0s.push(rr);
            c0s.push(cc);
            o0s.push(oo);
        }
    }
    let cnt = mags.len();
    for ir in 0..2 {
        for ic in 0..2 {
            for io in 0..2 {
                for k in 0..cnt {
                    let wr = mags[k] * if ir == 1 { drs[k] } else { 1.0 - drs[k] };
                    let wc = wr * if ic == 1 { dcs[k] } else { 1.0 - dcs[k] };
                    let wo = wc * if io == 1 { dos[k] } else { 1.0 - dos[k] };
                    let o = (o0s[k] + io as i64).rem_euclid(N as i64);
                    let r = (r0s[k] + 1 + ir as i64) as usize;
                    let c = (c0s[k] + 1 + ic as i64) as usize;
                    hist[r * 60 + c * 10 + o as usize] += wo;
                }
            }
        }
    }
    let mut v = [0.0_f64; 128];
    let mut sum = 0.0_f64;
    let mut k = 0;
    for r in 1..=4 {
        for c in 1..=4 {
            for o in 0..8 {
                let val = hist[r * 60 + c * 10 + o];
                v[k] = val;
                sum += val * val;
                k += 1;
            }
        }
    }
    let nrm = sum.sqrt();
    if nrm <= 0.0 {
        for o in out.iter_mut() {
            *o = 0.0;
        }
        return;
    }
    let clip = MAG_CLIP * nrm;
    let mut sum2 = 0.0_f64;
    for val in v.iter_mut() {
        *val = if *val > clip { clip } else { *val };
        sum2 += *val * *val;
    }
    let nrm2 = sum2.sqrt();
    let scale = if nrm2 > 1e-12 { nrm2 } else { 1e-12 };
    for (o, val) in out.iter_mut().zip(v.iter()) {
        *o = (*val / scale) as f32 as f64;
    }
}
