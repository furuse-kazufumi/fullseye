//! SIFT/ORB and descriptor matching kernels.
//!
//! The implementation deliberately mirrors the reference implementation in
//! `featmatch.py`.  Feature arithmetic is f64, as in NumPy/SciPy; only the
//! public SIFT descriptor is narrowed to f32.  This is intentional: matching
//! the algorithm and its stages comes before the later rayon optimization.

#![allow(clippy::needless_range_loop)]
#![allow(clippy::too_many_arguments)]
#![allow(clippy::type_complexity)]

use pyo3::exceptions::PyValueError;
use pyo3::PyResult;
use rayon::prelude::*;
use std::sync::OnceLock;

use crate::kernels;

#[derive(Debug)]
pub(crate) struct SiftResult {
    pub xy: Vec<f64>,
    pub scale: Vec<f64>,
    pub angle: Vec<f64>,
    pub response: Vec<f64>,
    pub octave: Vec<i64>,
    pub descriptors: Vec<f32>,
}

#[derive(Debug)]
pub(crate) struct OrbResult {
    pub xy: Vec<f64>,
    pub scale: Vec<f64>,
    pub angle: Vec<f64>,
    pub response: Vec<f64>,
    pub octave: Vec<i64>,
    pub descriptors: Vec<u8>,
}

#[derive(Debug)]
pub(crate) struct MatchResult {
    pub idx: Vec<i64>,
    pub distance: Vec<f64>,
    pub ratio_value: Vec<f64>,
}

fn clamp_index(index: isize, len: usize) -> usize {
    index.clamp(0, len as isize - 1) as usize
}

fn image_at(a: &[f64], h: usize, w: usize, y: isize, x: isize) -> f64 {
    a[clamp_index(y, h) * w + clamp_index(x, w)]
}

pub(crate) fn gaussian(input: &[f64], h: usize, w: usize, sigma: f64, reflect: bool) -> Vec<f64> {
    kernels::gaussian_f64(input, h, w, sigma, reflect)
}

fn bilinear(a: &[f64], h: usize, w: usize, y: f64, x: f64) -> f64 {
    let y0 = y.floor() as isize;
    let x0 = x.floor() as isize;
    let fy = y - y.floor();
    let fx = x - x.floor();
    let p00 = image_at(a, h, w, y0, x0);
    let p01 = image_at(a, h, w, y0, x0 + 1);
    let p10 = image_at(a, h, w, y0 + 1, x0);
    let p11 = image_at(a, h, w, y0 + 1, x0 + 1);
    (p00 * (1.0 - fx) + p01 * fx) * (1.0 - fy) + (p10 * (1.0 - fx) + p11 * fx) * fy
}

fn upsample2(a: &[f64], h: usize, w: usize) -> (Vec<f64>, usize, usize) {
    let oh = 2 * h - 1;
    let ow = 2 * w - 1;
    let mut out = vec![0.0; oh * ow];
    for y in 0..oh {
        for x in 0..ow {
            out[y * ow + x] = bilinear(a, h, w, y as f64 * 0.5, x as f64 * 0.5);
        }
    }
    (out, oh, ow)
}

fn downsample(a: &[f64], h: usize, w: usize) -> (Vec<f64>, usize, usize) {
    let oh = h.div_ceil(2);
    let ow = w.div_ceil(2);
    let mut out = vec![0.0; oh * ow];
    for y in 0..oh {
        for x in 0..ow {
            out[y * ow + x] = a[(2 * y) * w + 2 * x];
        }
    }
    (out, oh, ow)
}

fn empty_sift() -> SiftResult {
    SiftResult {
        xy: Vec::new(),
        scale: Vec::new(),
        angle: Vec::new(),
        response: Vec::new(),
        octave: Vec::new(),
        descriptors: Vec::new(),
    }
}

fn empty_orb() -> OrbResult {
    OrbResult {
        xy: Vec::new(),
        scale: Vec::new(),
        angle: Vec::new(),
        response: Vec::new(),
        octave: Vec::new(),
        descriptors: Vec::new(),
    }
}

fn is_extremum(dogs: &[Vec<f64>], l: usize, y: usize, x: usize, w: usize) -> bool {
    let v = dogs[l][y * w + x];
    let mut high = true;
    let mut low = true;
    for dl in l - 1..=l + 1 {
        for dy in y - 1..=y + 1 {
            for dx in x - 1..=x + 1 {
                if dl != l || dy != y || dx != x {
                    let n = dogs[dl][dy * w + dx];
                    high &= v >= n;
                    low &= v <= n;
                }
            }
        }
    }
    (high || low) && v.abs() > 0.0
}

fn round_even(v: f64) -> isize {
    let floor = v.floor();
    let frac = v - floor;
    let rounded = if frac < 0.5 {
        floor
    } else if frac > 0.5 {
        floor + 1.0
    } else if (floor as i64) % 2 == 0 {
        floor
    } else {
        floor + 1.0
    };
    rounded as isize
}

fn offset_index(center: usize, offset: isize, len: usize) -> Option<usize> {
    let index = if offset >= 0 {
        center.checked_add(offset as usize)?
    } else {
        center.checked_sub(offset.unsigned_abs())?
    };
    (index < len).then_some(index)
}

pub(crate) fn orientation(
    g: &[f64],
    h: usize,
    w: usize,
    y: usize,
    x: usize,
    sigma: f64,
) -> Vec<f64> {
    let bins = 36usize;
    let radius = round_even(4.5 * sigma);
    let mut hist = [0.0f64; 36];
    for dy in -radius..=radius {
        for dx in -radius..=radius {
            if dx * dx + dy * dy > radius * radius {
                continue;
            }
            let yy = y as isize + dy;
            let xx = x as isize + dx;
            if yy < 1 || yy >= h as isize - 1 || xx < 1 || xx >= w as isize - 1 {
                continue;
            }
            let gx =
                g[yy as usize * w + (xx as usize + 1)] - g[yy as usize * w + (xx as usize - 1)];
            let gy =
                g[(yy as usize + 1) * w + xx as usize] - g[(yy as usize - 1) * w + xx as usize];
            let weight = (-(dx * dx + dy * dy) as f64 / (2.0 * (1.5 * sigma).powi(2))).exp();
            let mut b =
                (gy.atan2(gx) / (2.0 * std::f64::consts::PI) * bins as f64).floor() as isize;
            b = b.rem_euclid(bins as isize);
            hist[b as usize] += (gx * gx + gy * gy).sqrt() * weight;
        }
    }
    let raw = hist;
    for i in 0..bins {
        hist[i] = (raw[(i + bins - 2) % bins] + raw[(i + 2) % bins]) / 16.0
            + (raw[(i + bins - 1) % bins] + raw[(i + 1) % bins]) * 4.0 / 16.0
            + raw[i] * 6.0 / 16.0;
    }
    let mut best = 0usize;
    for i in 1..bins {
        if hist[i] > hist[best] {
            best = i;
        }
    }
    if hist[best] <= 0.0 {
        return Vec::new();
    }
    let mut out = Vec::new();
    for k in 0..bins {
        let left = hist[(k + bins - 1) % bins];
        let right = hist[(k + 1) % bins];
        if hist[k] > left && hist[k] > right && hist[k] >= 0.8 * hist[best] {
            let denom = left - 2.0 * hist[k] + right;
            let d = if denom.abs() > 1e-15 {
                0.5 * (left - right) / denom
            } else {
                0.0
            };
            out.push(
                ((k as f64 + 0.5 + d) / bins as f64 * 2.0 * std::f64::consts::PI)
                    .rem_euclid(2.0 * std::f64::consts::PI),
            );
        }
    }
    out
}

pub(crate) fn sift_descriptor(
    g: &[f64],
    h: usize,
    w: usize,
    y: usize,
    x: usize,
    angle: f64,
    sigma: f64,
) -> Option<[f32; 128]> {
    let mut hist = [0.0f64; 128];
    let radius = round_even(3.0 * sigma * 2.0_f64.sqrt() * 2.5);
    let c = angle.cos();
    let s = angle.sin();
    for dy in -radius..=radius {
        for dx in -radius..=radius {
            let yy = y as isize + dy;
            let xx = x as isize + dx;
            if yy < 1 || yy >= h as isize - 1 || xx < 1 || xx >= w as isize - 1 {
                continue;
            }
            let c_rot = dx as f64 * c + dy as f64 * s;
            let r_rot = -dx as f64 * s + dy as f64 * c;
            let rx = c_rot / (3.0 * sigma);
            let ry = r_rot / (3.0 * sigma);
            let cb = rx + 1.5;
            let rb = ry + 1.5;
            if !(cb > -1.0 && cb < 4.0 && rb > -1.0 && rb < 4.0) {
                continue;
            }
            let gx = g[yy as usize * w + xx as usize + 1] - g[yy as usize * w + xx as usize - 1];
            let gy =
                g[(yy as usize + 1) * w + xx as usize] - g[(yy as usize - 1) * w + xx as usize];
            let mag = (gx * gx + gy * gy).sqrt() * (-(rx * rx + ry * ry) / (0.5 * 4.0 * 4.0)).exp();
            let ob = (gy.atan2(gx) - angle).rem_euclid(2.0 * std::f64::consts::PI)
                / (2.0 * std::f64::consts::PI)
                * 8.0;
            let r0 = rb.floor() as isize;
            let c0 = cb.floor() as isize;
            let o0 = ob.floor() as isize;
            for ir in 0..=1 {
                let wr = if ir == 0 {
                    1.0 - (rb - r0 as f64)
                } else {
                    rb - r0 as f64
                };
                for ic in 0..=1 {
                    let wc = if ic == 0 {
                        1.0 - (cb - c0 as f64)
                    } else {
                        cb - c0 as f64
                    };
                    for io in 0..=1 {
                        let wo = if io == 0 {
                            1.0 - (ob - o0 as f64)
                        } else {
                            ob - o0 as f64
                        };
                        let rr = r0 + ir as isize;
                        let cc = c0 + ic as isize;
                        if (0..4).contains(&rr) && (0..4).contains(&cc) {
                            let oo = (o0 + io as isize).rem_euclid(8) as usize;
                            hist[(rr as usize * 4 + cc as usize) * 8 + oo] += mag * wr * wc * wo;
                        }
                    }
                }
            }
        }
    }
    let mut norm = hist.iter().map(|v| v * v).sum::<f64>().sqrt();
    if norm <= 1e-12 {
        return None;
    }
    for v in &mut hist {
        *v = (*v / norm).min(0.2);
    }
    norm = hist.iter().map(|v| v * v).sum::<f64>().sqrt();
    for v in &mut hist {
        *v /= norm.max(1e-12);
    }
    Some(hist.map(|v| v as f32))
}

/// SIFT core: Gaussian octaves, DoG extrema, orientation, and 128-D descriptor.
fn solve3(mut a: [[f64; 3]; 3], mut b: [f64; 3]) -> Option<[f64; 3]> {
    for col in 0..3 {
        let mut pivot = col;
        for row in col + 1..3 {
            if a[row][col].abs() > a[pivot][col].abs() {
                pivot = row;
            }
        }
        if a[pivot][col].abs() <= 1e-18 {
            return None;
        }
        if pivot != col {
            a.swap(pivot, col);
            b.swap(pivot, col);
        }
        for row in col + 1..3 {
            let f = a[row][col] / a[col][col];
            for j in col..3 {
                a[row][j] -= f * a[col][j];
            }
            b[row] -= f * b[col];
        }
    }
    let mut x = [0.0; 3];
    for row in (0..3).rev() {
        let mut v = b[row];
        for j in row + 1..3 {
            v -= a[row][j] * x[j];
        }
        x[row] = v / a[row][row];
    }
    Some(x)
}

pub(crate) fn sift(
    input: &[f64],
    h: usize,
    w: usize,
    n_octaves: Option<usize>,
    s: usize,
    sigma0: f64,
    contrast: f64,
    edge: f64,
    max_features: usize,
    double_image: bool,
) -> SiftResult {
    let (mut base, mut bh, mut bw) = if double_image {
        upsample2(input, h, w)
    } else {
        (input.to_vec(), h, w)
    };
    let blur0 = if double_image { 1.0 } else { 0.5 };
    base = gaussian(
        &base,
        bh,
        bw,
        (sigma0 * sigma0 - blur0 * blur0).sqrt(),
        false,
    );
    let octaves = n_octaves.unwrap_or_else(|| {
        (round_even((bh.min(bw) as f64).log2()) as usize)
            .saturating_sub(3)
            .max(1)
    });
    let mut candidates: Vec<(f64, f64, f64, f64, f64, i64, Vec<f32>)> = Vec::new();
    let up = if double_image { 2.0 } else { 1.0 };
    for o in 0..octaves {
        if bh < 2 * 5 + 3 || bw < 2 * 5 + 3 {
            break;
        }
        let mut gs = Vec::with_capacity(s + 3);
        gs.push(base.clone());
        let k = 2.0f64.powf(1.0 / s as f64);
        for i in 1..s + 3 {
            let prev = sigma0 * k.powi((i - 1) as i32);
            let inc = ((prev * k).powi(2) - prev.powi(2)).sqrt();
            gs.push(gaussian(gs.last().unwrap(), bh, bw, inc, false));
        }
        let dogs: Vec<Vec<f64>> = gs
            .windows(2)
            .map(|pair| pair[1].iter().zip(&pair[0]).map(|(a, b)| a - b).collect())
            .collect();
        let threshold = 0.5 * contrast / s as f64;
        for l in 1..=s {
            for y in 5..bh - 5 {
                for x in 5..bw - 5 {
                    let value = dogs[l][y * bw + x];
                    if value.abs() <= threshold || !is_extremum(&dogs, l, y, x, bw) {
                        continue;
                    }
                    let mut lay = l as isize;
                    let mut yy = y as isize;
                    let mut xx = x as isize;
                    let mut offset = [0.0; 3];
                    let mut converged = false;
                    for _ in 0..5 {
                        if lay < 1
                            || lay > s as isize
                            || yy < 5
                            || yy >= bh as isize - 5
                            || xx < 5
                            || xx >= bw as isize - 5
                        {
                            break;
                        }
                        let li = lay as usize;
                        let yi = yy as usize;
                        let xi = xx as usize;
                        let c = dogs[li][yi * bw + xi];
                        let dx = (dogs[li][yi * bw + xi + 1] - dogs[li][yi * bw + xi - 1]) * 0.5;
                        let dy =
                            (dogs[li][(yi + 1) * bw + xi] - dogs[li][(yi - 1) * bw + xi]) * 0.5;
                        let ds = (dogs[li + 1][yi * bw + xi] - dogs[li - 1][yi * bw + xi]) * 0.5;
                        let dxx = dogs[li][yi * bw + xi + 1] + dogs[li][yi * bw + xi - 1] - 2.0 * c;
                        let dyy =
                            dogs[li][(yi + 1) * bw + xi] + dogs[li][(yi - 1) * bw + xi] - 2.0 * c;
                        let dss = dogs[li + 1][yi * bw + xi] + dogs[li - 1][yi * bw + xi] - 2.0 * c;
                        let dxy = (dogs[li][(yi + 1) * bw + xi + 1]
                            - dogs[li][(yi + 1) * bw + xi - 1]
                            - dogs[li][(yi - 1) * bw + xi + 1]
                            + dogs[li][(yi - 1) * bw + xi - 1])
                            * 0.25;
                        let dxs = (dogs[li + 1][yi * bw + xi + 1]
                            - dogs[li + 1][yi * bw + xi - 1]
                            - dogs[li - 1][yi * bw + xi + 1]
                            + dogs[li - 1][yi * bw + xi - 1])
                            * 0.25;
                        let dys = (dogs[li + 1][(yi + 1) * bw + xi]
                            - dogs[li + 1][(yi - 1) * bw + xi]
                            - dogs[li - 1][(yi + 1) * bw + xi]
                            + dogs[li - 1][(yi - 1) * bw + xi])
                            * 0.25;
                        let det = dxx * (dyy * dss - dys * dys) - dxy * (dxy * dss - dxs * dys)
                            + dxs * (dxy * dys - dxs * dyy);
                        let o = if det.abs() > 1e-18 {
                            solve3(
                                [[dxx, dxy, dxs], [dxy, dyy, dys], [dxs, dys, dss]],
                                [-dx, -dy, -ds],
                            )
                        } else {
                            None
                        };
                        let Some(o) = o else {
                            break;
                        };
                        if o.iter().any(|v| !v.is_finite() || v.abs() > 1e3) {
                            break;
                        }
                        if o.iter().all(|v| v.abs() < 0.5) {
                            offset = o;
                            converged = true;
                            break;
                        }
                        lay += round_even(o[2]);
                        yy += round_even(o[1]);
                        xx += round_even(o[0]);
                    }
                    if !converged {
                        continue;
                    }
                    let li = lay as usize;
                    let yi = yy as usize;
                    let xi = xx as usize;
                    let c = dogs[li][yi * bw + xi];
                    let dx = (dogs[li][yi * bw + xi + 1] - dogs[li][yi * bw + xi - 1]) * 0.5;
                    let dy = (dogs[li][(yi + 1) * bw + xi] - dogs[li][(yi - 1) * bw + xi]) * 0.5;
                    let ds = (dogs[li + 1][yi * bw + xi] - dogs[li - 1][yi * bw + xi]) * 0.5;
                    let val = c + 0.5 * (dx * offset[0] + dy * offset[1] + ds * offset[2]);
                    let dxx = dogs[li][yi * bw + xi + 1] + dogs[li][yi * bw + xi - 1] - 2.0 * c;
                    let dyy = dogs[li][(yi + 1) * bw + xi] + dogs[li][(yi - 1) * bw + xi] - 2.0 * c;
                    let dxy = (dogs[li][(yi + 1) * bw + xi + 1]
                        - dogs[li][(yi + 1) * bw + xi - 1]
                        - dogs[li][(yi - 1) * bw + xi + 1]
                        + dogs[li][(yi - 1) * bw + xi - 1])
                        * 0.25;
                    let det2 = dxx * dyy - dxy * dxy;
                    let tr = dxx + dyy;
                    if val.abs() * (s as f64) < contrast
                        || det2 <= 0.0
                        || tr * tr * edge >= (edge + 1.0).powi(2) * det2
                    {
                        continue;
                    }
                    let sig = sigma0 * 2.0f64.powf((lay as f64 + offset[2]) / s as f64);
                    let yf = yy as f64 + offset[1];
                    let xf = xx as f64 + offset[0];
                    let yi2 = round_even(yf) as usize;
                    let xi2 = round_even(xf) as usize;
                    let factor = 2.0f64.powi(o as i32) / up;
                    for ang in orientation(&gs[li], bh, bw, yi2, xi2, sig) {
                        let Some(desc) = sift_descriptor(&gs[li], bh, bw, yi2, xi2, ang, sig)
                        else {
                            continue;
                        };
                        candidates.push((
                            val.abs(),
                            xf * factor,
                            yf * factor,
                            sig * factor,
                            ang.to_degrees(),
                            o as i64,
                            desc.to_vec(),
                        ));
                    }
                }
            }
        }
        let (next, nh, nw) = downsample(&gs[s], bh, bw);
        base = next;
        bh = nh;
        bw = nw;
    }
    candidates.sort_by(|a, b| b.0.total_cmp(&a.0));
    candidates.truncate(max_features);
    let mut out = empty_sift();
    for (score, x, y, scale, angle, octave, descriptor) in candidates {
        out.xy.extend([x, y]);
        out.scale.push(scale);
        out.angle.push(angle.rem_euclid(360.0));
        out.response.push(score);
        out.octave.push(octave);
        out.descriptors.extend(descriptor);
    }
    out
}

#[allow(dead_code)]
const ORB_PATTERN: &str = "-1,-2,-7,0;-2,-6,1,-5;3,1,-4,10;2,-7,5,2;-2,10,-5,1;-13,0,2,0;-2,-2,5,-11;1,1,-8,-4;4,-3,-3,-2;2,5,1,2;8,-6,5,-10;0,1,-5,-2;-1,-1,6,9;-1,1,-1,3;-4,-1,1,-9;5,-7,3,-6;-8,7,-1,-1;-2,-12,8,5;-7,9,-6,-6;3,4,1,2;-8,-4,-2,-4;5,-4,-2,-4;5,5,0,-5;3,2,0,-4;-8,1,5,9;9,-1,-1,-5;-2,9,-2,2;-7,1,0,-6;-1,10,6,-5;4,-4,3,-9;1,3,3,0;1,5,5,8;-8,3,3,4;4,-5,-3,-4;8,-10,9,9;3,1,-2,5;6,-11,6,0;4,-2,7,-9;-1,4,4,10;6,7,-1,-10;6,3,-3,-5;-3,-2,-6,10;0,-13,-2,-7;-2,8,6,5;4,-3,-3,5;0,0,-1,4;-5,5,1,6;-8,-1,4,-8;-4,-7,-7,-6;-2,9,4,8;6,1,-2,-6;10,-1,1,1;-10,-3,-3,-10;-9,1,6,-4;-4,-10,-8,-4;-6,2,-4,7;-1,1,-4,6;-9,-1,-9,-7;9,5,-6,5;-1,-1,3,1;13,0,3,-3;-4,1,3,1;-8,-8,0,8;3,4,1,-7;1,-1,-2,5;4,2,-4,4;0,5,-4,0;3,0,-3,0;-6,2,-5,2;-3,8,-4,-4;-4,9,8,0;-3,-6,-2,1;-7,-1,-6,-7;-11,0,0,-9;-8,1,-5,4;3,-2,3,-1;1,5,-5,10;1,-5,-3,5;0,-2,7,-7;1,7,3,0;5,5,4,8;-8,-8,-4,-2;-3,10,-6,4;11,4,2,-6;8,1,2,-1;7,-3,-2,-1;-5,7,2,4;-7,3,-1,11;-13,0,2,-2;-3,-5,-9,4;-2,-4,4,-9;-9,6,-6,8;10,-2,-7,-5;3,-2,3,3;-4,-5,6,3;-3,7,-2,-4;-1,8,-5,-3;-2,1,2,12;-2,-2,-1,-6;-6,6,2,1;5,6,4,-10;-6,5,5,-8;-10,5,-1,7;-1,-5,-5,-2;2,6,-4,5;0,6,1,3;-2,4,-8,10;4,5,-4,-6;2,-3,-7,0;-2,5,-7,0;-5,6,3,9;-10,1,-1,2;8,8,1,-2;-6,2,3,-4;4,-2,2,-4;0,13,4,1;-3,1,-7,1;-1,1,4,3;0,-10,2,-9;-11,6,-7,4;-2,-6,-10,6;-7,8,2,-2;-2,2,3,7;0,2,13,3;4,1,-5,-1;8,-5,-11,1;-7,2,-2,-10;1,-3,2,-2;-4,10,-2,-11;-4,4,4,-10;3,7,3,-7;-2,-1,1,2;1,8,-3,6;-1,-1,3,-5;-3,6,7,3;5,1,1,4;3,-4,10,9;-4,0,2,-3;-9,1,-1,0;2,-3,-5,-7;0,3,-3,-9;10,6,-2,-8;8,1,-1,0;4,-9,-4,7;-3,-1,8,-10;1,-5,-11,-1;-2,1,-6,6;-3,1,2,4;-7,0,-9,5;2,4,-6,-10;-5,6,-4,3;6,-2,-8,-7;3,-3,1,6;-10,0,-3,-6;3,-4,-8,-4;-2,-5,1,-8;6,6,-5,1;8,1,-7,4;5,3,-3,2;-3,7,-9,3;-10,-2,-9,-2;-6,8,-4,-6;5,-2,-3,3;3,2,2,-6;1,3,3,1;1,-2,0,-6;-2,3,-6,8;-8,4,0,-1;1,-5,2,-5;-2,13,4,1;-7,4,-2,2;2,-6,-11,4;2,-2,2,2;0,7,11,6;-4,-7,-3,2;3,0,-4,5;7,0,6,4;3,0,-1,3;0,-8,-7,1;3,5,7,-2;7,-6,5,-4;7,-9,1,3;-3,11,-1,0;5,2,-2,-3;4,6,3,2;-6,6,8,7;1,-3,1,6;5,-11,2,-7;4,-3,7,-7;-2,5,3,-3;8,2,-3,-10;-7,5,1,1;-4,-4,1,2;10,8,-6,0;3,0,3,-2;7,-4,2,5;1,2,-8,0;-4,-9,-2,-5;-4,-3,5,9;-2,1,3,-4;-4,-4,-6,1;3,4,-2,9;4,-9,4,1;1,5,5,-8;0,2,-1,-4;7,1,5,-11;0,-12,-11,6;-2,1,6,9;2,-3,2,4;1,-7,1,-2;1,1,-4,9;3,-1,-1,-1;-1,6,-1,-2;-10,7,11,-4;-9,-5,-1,-11;-2,-12,6,4;3,4,1,1;0,0,3,-3;-4,-4,0,-3;3,4,-7,4;4,-9,3,-3;5,2,-4,11;-7,5,-9,-1;0,-4,2,-3;-2,-12,-4,0;-4,0,7,-4;2,9,-2,6;6,-3,-9,5;7,-4,-5,7;3,3,2,0;3,12,10,-3;-3,9,-3,2;-7,4,-2,6;3,-6,5,5;-2,-5,-3,2;8,-8,-3,-2;1,-6,-5,-2;0,5,6,7;4,-6,1,3;-5,7,10,-2;-5,-9,-9,1;-5,-4,0,-1;-6,5,-7,9;7,11,-3,-4;-3,8,6,3;-5,-2,0,4;-3,-6,-3,11;-2,9,-5,0;-5,5,-4,-7;2,-7,-4,1;8,6,-2,11;0,-7,3,-3;-7,6,-1,-4;0,-3,9,6;-6,0,-7,-6;-8,0,-1,-3";

#[allow(dead_code)]
fn orb_pairs() -> &'static [[i16; 4]; 256] {
    static PAIRS: OnceLock<[[i16; 4]; 256]> = OnceLock::new();
    PAIRS.get_or_init(|| {
        let mut out = [[0i16; 4]; 256];
        for (i, item) in ORB_PATTERN.split(';').enumerate() {
            for (j, value) in item.split(',').enumerate() {
                out[i][j] = value.parse().unwrap();
            }
        }
        out
    })
}

pub(crate) fn parse_orb_pairs(values: &[f64]) -> Option<[[f64; 4]; 256]> {
    if values.len() != 256 * 4 {
        return None;
    }
    let mut out = [[0.0; 4]; 256];
    for i in 0..256 {
        for j in 0..4 {
            out[i][j] = values[i * 4 + j];
        }
    }
    Some(out)
}

fn fast_points(a: &[f64], h: usize, w: usize, threshold: f64) -> Vec<(usize, usize, f64)> {
    const CIRCLE: [(isize, isize); 16] = [
        (0, -3),
        (1, -3),
        (2, -2),
        (3, -1),
        (3, 0),
        (3, 1),
        (2, 2),
        (1, 3),
        (0, 3),
        (-1, 3),
        (-2, 2),
        (-3, 1),
        (-3, 0),
        (-3, -1),
        (-2, -2),
        (-1, -3),
    ];
    let mut scores = vec![0.0; h * w];
    for y in 3..h.saturating_sub(3) {
        for x in 3..w.saturating_sub(3) {
            let p = a[y * w + x];
            let mut bright = [false; 16];
            let mut dark = [false; 16];
            let mut score = 0.0;
            for (i, &(dx, dy)) in CIRCLE.iter().enumerate() {
                let v = a[(y as isize + dy) as usize * w + (x as isize + dx) as usize];
                bright[i] = v > p + threshold;
                dark[i] = v < p - threshold;
                score += (v - p).abs();
            }
            let ok = (0..16).any(|start| (0..9).all(|j| bright[(start + j) % 16]))
                || (0..16).any(|start| (0..9).all(|j| dark[(start + j) % 16]));
            if ok {
                scores[y * w + x] = score;
            }
        }
    }
    let mut out = Vec::new();
    for y in 0..h {
        for x in 0..w {
            let score = scores[y * w + x];
            if score < 1e-9 {
                continue;
            }
            let mut max_score = f64::NEG_INFINITY;
            for yy in y.saturating_sub(2)..=(y + 2).min(h - 1) {
                for xx in x.saturating_sub(2)..=(x + 2).min(w - 1) {
                    max_score = max_score.max(scores[yy * w + xx]);
                }
            }
            if score == max_score {
                out.push((y, x, score));
            }
        }
    }
    out.sort_by(|a, b| b.2.total_cmp(&a.2));
    out
}

/// ORB core: FAST-9, Harris ranking, centroid orientation, and steered BRIEF.
pub(crate) fn orb(
    input: &[f64],
    h: usize,
    w: usize,
    pairs: &[[f64; 4]; 256],
    n_features: usize,
    n_levels: usize,
    scale_factor: f64,
    threshold: f64,
    harris_k: f64,
) -> OrbResult {
    let weights: Vec<f64> = (0..n_levels)
        .map(|l| scale_factor.powi(-2 * l as i32))
        .collect();
    let sum: f64 = weights.iter().sum();
    let alloc: Vec<usize> = weights
        .iter()
        .map(|v| round_even(n_features as f64 * v / sum).max(0) as usize)
        .collect();
    let mut rows: Vec<(f64, f64, f64, f64, f64, i64, Vec<u8>)> = Vec::new();
    for lev in 0..n_levels {
        let scale = scale_factor.powi(lev as i32);
        let (mut level, lh, lw) = if lev == 0 {
            (input.to_vec(), h, w)
        } else {
            let sm = gaussian(input, h, w, 0.5 * (scale * scale - 1.0).sqrt(), false);
            let hh = (round_even(h as f64 / scale) as usize).max(1);
            let ww = (round_even(w as f64 / scale) as usize).max(1);
            let mut v = vec![0.0; hh * ww];
            for y in 0..hh {
                for x in 0..ww {
                    v[y * ww + x] = bilinear(&sm, h, w, y as f64 * scale, x as f64 * scale);
                }
            }
            (v, hh, ww)
        };
        if lh < 35 || lw < 35 || alloc[lev] == 0 {
            continue;
        }
        let points = fast_points(&level, lh, lw, threshold)
            .into_iter()
            .filter(|(y, x, _)| *y >= 18 && *x >= 18 && *y + 18 < lh && *x + 18 < lw)
            .collect::<Vec<_>>();
        let mut scored = Vec::new();
        let mut gx = vec![0.0; lh * lw];
        let mut gy = vec![0.0; lh * lw];
        for y in 0..lh {
            for x in 0..lw {
                gx[y * lw + x] = if x == 0 {
                    level[y * lw + 1] - level[y * lw]
                } else if x + 1 == lw {
                    level[y * lw + x] - level[y * lw + x - 1]
                } else {
                    (level[y * lw + x + 1] - level[y * lw + x - 1]) * 0.5
                };
                gy[y * lw + x] = if y == 0 {
                    level[lw + x] - level[x]
                } else if y + 1 == lh {
                    level[y * lw + x] - level[(y - 1) * lw + x]
                } else {
                    (level[(y + 1) * lw + x] - level[(y - 1) * lw + x]) * 0.5
                };
            }
        }
        let gx2: Vec<f64> = gx.iter().map(|v| v * v).collect();
        let gy2: Vec<f64> = gy.iter().map(|v| v * v).collect();
        let gxy: Vec<f64> = gx.iter().zip(&gy).map(|(a, b)| a * b).collect();
        let ixx = gaussian(&gx2, lh, lw, 1.0, true);
        let iyy = gaussian(&gy2, lh, lw, 1.0, true);
        let ixy = gaussian(&gxy, lh, lw, 1.0, true);
        for (y, x, _) in points {
            let a = ixx[y * lw + x];
            let b = iyy[y * lw + x];
            let c = ixy[y * lw + x];
            scored.push((a * b - c * c - harris_k * (a + b) * (a + b), y, x));
        }
        scored.sort_by(|a, b| b.0.total_cmp(&a.0));
        let smooth = gaussian(&level, lh, lw, 2.0, false);
        let selected: Vec<_> = scored.into_iter().take(alloc[lev]).collect();
        let extracted: Vec<_> = selected
            .par_iter()
            .filter_map(|(score, y, x)| {
                let mut m01 = 0.0;
                let mut m10 = 0.0;
                for dy in -15..=15 {
                    for dx in -15..=15 {
                        if dx * dx + dy * dy <= 225 {
                            let value = level
                                [(*y as isize + dy) as usize * lw + (*x as isize + dx) as usize];
                            m01 += value * dy as f64;
                            m10 += value * dx as f64;
                        }
                    }
                }
                let angle = m01.atan2(m10);
                let c = angle.cos();
                let s = angle.sin();
                let mut desc = vec![0u8; 32];
                for (bit, p) in pairs.iter().enumerate() {
                    let ax = round_even(c * p[0] - s * p[1]);
                    let ay = round_even(s * p[0] + c * p[1]);
                    let bx = round_even(c * p[2] - s * p[3]);
                    let by = round_even(s * p[2] + c * p[3]);
                    let (Some(ay), Some(ax), Some(by), Some(bx)) = (
                        offset_index(*y, ay, lh),
                        offset_index(*x, ax, lw),
                        offset_index(*y, by, lh),
                        offset_index(*x, bx, lw),
                    ) else {
                        return None;
                    };
                    if smooth[ay * lw + ax] < smooth[by * lw + bx] {
                        desc[bit / 8] |= 1 << (7 - bit % 8);
                    }
                }
                Some((*score, *y, *x, angle, desc))
            })
            .collect();
        for (score, y, x, angle, desc) in extracted {
            rows.push((
                score,
                x as f64 * scale,
                y as f64 * scale,
                31.0 * scale,
                angle.to_degrees(),
                lev as i64,
                desc,
            ));
        }
        level.clear();
    }
    rows.sort_by(|a, b| b.0.total_cmp(&a.0));
    rows.truncate(n_features);
    let mut out = empty_orb();
    for (score, x, y, scale, angle, lev, desc) in rows {
        out.xy.extend([x, y]);
        out.scale.push(scale);
        out.angle.push(angle.rem_euclid(360.0));
        out.response.push(score);
        out.octave.push(lev);
        out.descriptors.extend(desc);
    }
    out
}

fn validate_match(ratio: f64, max_distance: Option<f64>) -> PyResult<()> {
    if !ratio.is_finite() || ratio <= 0.0 || ratio > 1.0 {
        return Err(PyValueError::new_err("ratio must be finite in (0, 1]"));
    }
    if let Some(v) = max_distance {
        if !v.is_finite() || v < 0.0 {
            return Err(PyValueError::new_err(
                "max_distance must be finite and non-negative",
            ));
        }
    }
    Ok(())
}

pub(crate) fn match_l2(
    a: &[f32],
    b: &[f32],
    na: usize,
    nb: usize,
    dim: usize,
    ratio: f64,
    mutual: bool,
    max_distance: Option<f64>,
) -> PyResult<MatchResult> {
    validate_match(ratio, max_distance)?;
    let cells = na.checked_mul(nb).ok_or_else(|| {
        PyValueError::new_err("match_l2: descriptor distance matrix is too large")
    })?;
    let mut d = vec![0.0f64; cells];
    for i in 0..na {
        for j in 0..nb {
            let mut s = 0.0;
            for k in 0..dim {
                let z = a[i * dim + k] as f64 - b[j * dim + k] as f64;
                s += z * z;
            }
            d[i * nb + j] = s;
        }
    }
    match_from_distances(&d, na, nb, ratio * ratio, mutual, max_distance, true)
}

pub(crate) fn match_l2_f64(
    a: &[f64],
    b: &[f64],
    na: usize,
    nb: usize,
    dim: usize,
    ratio: f64,
    mutual: bool,
    max_distance: Option<f64>,
) -> PyResult<MatchResult> {
    validate_match(ratio, max_distance)?;
    let cells = na.checked_mul(nb).ok_or_else(|| {
        PyValueError::new_err("match_l2_f64: descriptor distance matrix is too large")
    })?;
    let mut d = vec![0.0f64; cells];
    for i in 0..na {
        for j in 0..nb {
            let mut s = 0.0;
            for k in 0..dim {
                let z = a[i * dim + k] - b[j * dim + k];
                s += z * z;
            }
            if !s.is_finite() {
                return Err(PyValueError::new_err(
                    "match_l2_f64: distance overflowed to a non-finite value",
                ));
            }
            d[i * nb + j] = s;
        }
    }
    match_from_distances(&d, na, nb, ratio * ratio, mutual, max_distance, true)
}

pub(crate) fn match_hamming(
    a: &[u8],
    b: &[u8],
    na: usize,
    nb: usize,
    dim: usize,
    ratio: f64,
    mutual: bool,
    max_distance: Option<f64>,
) -> PyResult<MatchResult> {
    validate_match(ratio, max_distance)?;
    let cells = na.checked_mul(nb).ok_or_else(|| {
        PyValueError::new_err("match_hamming: descriptor distance matrix is too large")
    })?;
    let mut d = vec![0.0f64; cells];
    for i in 0..na {
        for j in 0..nb {
            d[i * nb + j] = (0..dim)
                .map(|k| (a[i * dim + k] ^ b[j * dim + k]).count_ones() as f64)
                .sum();
        }
    }
    match_from_distances(&d, na, nb, ratio, mutual, max_distance, false)
}

fn match_from_distances(
    d: &[f64],
    na: usize,
    nb: usize,
    ratio: f64,
    mutual: bool,
    max_distance: Option<f64>,
    l2: bool,
) -> PyResult<MatchResult> {
    if na == 0 || nb == 0 {
        return Ok(MatchResult {
            idx: Vec::new(),
            distance: Vec::new(),
            ratio_value: Vec::new(),
        });
    }
    let mut back = vec![0usize; nb];
    for j in 0..nb {
        back[j] = (0..na)
            .min_by(|&i, &k| d[i * nb + j].total_cmp(&d[k * nb + j]).then(i.cmp(&k)))
            .unwrap();
    }
    let mut out = MatchResult {
        idx: Vec::new(),
        distance: Vec::new(),
        ratio_value: Vec::new(),
    };
    for i in 0..na {
        let mut order: Vec<usize> = (0..nb).collect();
        order.sort_by(|&j, &k| d[i * nb + j].total_cmp(&d[i * nb + k]).then(j.cmp(&k)));
        let best = order[0];
        let best_d = d[i * nb + best];
        let second = if nb >= 2 {
            d[i * nb + order[1]]
        } else {
            f64::INFINITY
        };
        let passes_ratio = if second.is_finite() {
            best_d < ratio * second
        } else {
            true
        };
        let distance = if l2 { best_d.sqrt() } else { best_d };
        let passes_distance = max_distance.map(|m| distance <= m).unwrap_or(true);
        if passes_ratio && passes_distance && (!mutual || back[best] == i) {
            let rv = if second.is_finite() && second > 0.0 {
                if l2 {
                    (best_d / second).sqrt()
                } else {
                    best_d / second
                }
            } else {
                0.0
            };
            out.idx.extend([i as i64, best as i64]);
            out.distance.push(distance);
            out.ratio_value.push(rv);
        }
    }
    Ok(out)
}
