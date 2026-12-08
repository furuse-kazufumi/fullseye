//! SIFT/ORB and descriptor matching kernels.
//!
//! The implementation deliberately keeps the public Python boundary small:
//! feature extraction returns plain vectors and the PyO3 facade turns them
//! into NumPy arrays.  All image arithmetic is float32, the same precision as
//! the native image-kernel crate; ordering is made explicit with stable sorts.

#![allow(clippy::needless_range_loop)]
#![allow(clippy::too_many_arguments)]
#![allow(clippy::type_complexity)]

use crate::kernels::{gaussian_f32, reflect_index};
use pyo3::exceptions::PyValueError;
use pyo3::PyResult;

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

fn image_at(a: &[f32], h: usize, w: usize, y: isize, x: isize) -> f32 {
    a[reflect_index(y, h) * w + reflect_index(x, w)]
}

fn bilinear(a: &[f32], h: usize, w: usize, y: f32, x: f32) -> f32 {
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

fn upsample2(a: &[f32], h: usize, w: usize) -> (Vec<f32>, usize, usize) {
    let oh = 2 * h - 1;
    let ow = 2 * w - 1;
    let mut out = vec![0.0; oh * ow];
    for y in 0..oh {
        for x in 0..ow {
            out[y * ow + x] = bilinear(a, h, w, y as f32 * 0.5, x as f32 * 0.5);
        }
    }
    (out, oh, ow)
}

fn downsample(a: &[f32], h: usize, w: usize) -> (Vec<f32>, usize, usize) {
    let oh = (h / 2).max(1);
    let ow = (w / 2).max(1);
    let mut out = vec![0.0; oh * ow];
    for y in 0..oh {
        for x in 0..ow {
            out[y * ow + x] = a[(2 * y).min(h - 1) * w + (2 * x).min(w - 1)];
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

fn is_extremum(dogs: &[Vec<f32>], l: usize, y: usize, x: usize, w: usize) -> bool {
    let v = dogs[l][y * w + x];
    let mut high = true;
    let mut low = true;
    for dl in (l - 1)..=(l + 1) {
        for dy in (y - 1)..=(y + 1) {
            for dx in (x - 1)..=(x + 1) {
                if dl == l && dy == y && dx == x {
                    continue;
                }
                let n = dogs[dl][dy * w + dx];
                high &= v >= n;
                low &= v <= n;
            }
        }
    }
    (high || low) && v.abs() > 0.0
}

fn orientation(g: &[f32], h: usize, w: usize, y: usize, x: usize, sigma: f32) -> Option<f32> {
    let bins = 36usize;
    let radius = (4.5 * sigma).round() as isize;
    let mut hist = [0.0f32; 36];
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
            let weight = (-(dx * dx + dy * dy) as f32 / (2.0 * (1.5 * sigma).powi(2))).exp();
            let mut b =
                (gy.atan2(gx) / (2.0 * std::f32::consts::PI) * bins as f32).floor() as isize;
            b = b.rem_euclid(bins as isize);
            hist[b as usize] += (gx * gx + gy * gy).sqrt() * weight;
        }
    }
    let mut best = 0usize;
    for i in 1..bins {
        if hist[i] > hist[best] {
            best = i;
        }
    }
    if hist[best] <= 0.0 {
        return None;
    }
    let left = hist[(best + bins - 1) % bins];
    let right = hist[(best + 1) % bins];
    let denom = left - 2.0 * hist[best] + right;
    let offset = if denom.abs() > 1e-7 {
        0.5 * (left - right) / denom
    } else {
        0.0
    };
    Some(
        ((best as f32 + 0.5 + offset) / bins as f32 * 2.0 * std::f32::consts::PI)
            .rem_euclid(2.0 * std::f32::consts::PI),
    )
}

fn sift_descriptor(
    g: &[f32],
    h: usize,
    w: usize,
    y: usize,
    x: usize,
    angle: f32,
    sigma: f32,
) -> Option<[f32; 128]> {
    let mut hist = [0.0f32; 128];
    let radius = (3.0 * sigma * 2.8).ceil() as isize;
    let c = angle.cos();
    let s = angle.sin();
    for dy in -radius..=radius {
        for dx in -radius..=radius {
            let yy = y as isize + dy;
            let xx = x as isize + dx;
            if yy < 1 || yy >= h as isize - 1 || xx < 1 || xx >= w as isize - 1 {
                continue;
            }
            let rx = (dx as f32 * c + dy as f32 * s) / (3.0 * sigma);
            let ry = (-dx as f32 * s + dy as f32 * c) / (3.0 * sigma);
            let cb = rx + 1.5;
            let rb = ry + 1.5;
            if !(cb > -1.0 && cb < 4.0 && rb > -1.0 && rb < 4.0) {
                continue;
            }
            let gx = g[yy as usize * w + xx as usize + 1] - g[yy as usize * w + xx as usize - 1];
            let gy =
                g[(yy as usize + 1) * w + xx as usize] - g[(yy as usize - 1) * w + xx as usize];
            let mag = (gx * gx + gy * gy).sqrt() * (-(rx * rx + ry * ry) / 4.0).exp();
            let ob = (gy.atan2(gx) - angle).rem_euclid(2.0 * std::f32::consts::PI)
                / (2.0 * std::f32::consts::PI)
                * 8.0;
            let r0 = rb.floor() as isize;
            let c0 = cb.floor() as isize;
            let o0 = ob.floor() as isize;
            for ir in 0..=1 {
                let wr = if ir == 0 {
                    1.0 - (rb - r0 as f32)
                } else {
                    rb - r0 as f32
                };
                for ic in 0..=1 {
                    let wc = if ic == 0 {
                        1.0 - (cb - c0 as f32)
                    } else {
                        cb - c0 as f32
                    };
                    for io in 0..=1 {
                        let wo = if io == 0 {
                            1.0 - (ob - o0 as f32)
                        } else {
                            ob - o0 as f32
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
    let mut norm = hist.iter().map(|v| v * v).sum::<f32>().sqrt();
    if norm <= 1e-12 {
        return None;
    }
    for v in &mut hist {
        *v = (*v / norm).min(0.2);
    }
    norm = hist.iter().map(|v| v * v).sum::<f32>().sqrt();
    for v in &mut hist {
        *v /= norm.max(1e-12);
    }
    Some(hist)
}

/// SIFT core: Gaussian octaves, DoG extrema, orientation, and 128-D descriptor.
pub(crate) fn sift(
    input: &[f32],
    h: usize,
    w: usize,
    n_octaves: Option<usize>,
    s: usize,
    sigma0: f32,
    contrast: f32,
    edge: f32,
    max_features: usize,
    double_image: bool,
) -> SiftResult {
    let (mut base, mut bh, mut bw) = if double_image {
        upsample2(input, h, w)
    } else {
        (input.to_vec(), h, w)
    };
    let blur0 = if double_image { 1.0 } else { 0.5 };
    base = gaussian_f32(&base, bh, bw, (sigma0 * sigma0 - blur0 * blur0).sqrt());
    let octaves = n_octaves.unwrap_or_else(|| {
        ((bh.min(bw) as f32).log2().round() as usize)
            .saturating_sub(3)
            .max(1)
    });
    let mut candidates: Vec<(f32, f64, f64, f64, f64, i64, Vec<f32>)> = Vec::new();
    let up = if double_image { 2.0 } else { 1.0 };
    for o in 0..octaves {
        if bh < 2 * 5 + 3 || bw < 2 * 5 + 3 {
            break;
        }
        let mut gs = Vec::with_capacity(s + 3);
        gs.push(base.clone());
        let k = 2.0f32.powf(1.0 / s as f32);
        for i in 1..(s + 3) {
            let prev = sigma0 * k.powi((i - 1) as i32);
            let inc = ((prev * k).powi(2) - prev.powi(2)).sqrt();
            gs.push(gaussian_f32(gs.last().unwrap(), bh, bw, inc));
        }
        let dogs: Vec<Vec<f32>> = gs
            .windows(2)
            .map(|pair| pair[1].iter().zip(&pair[0]).map(|(a, b)| a - b).collect())
            .collect();
        let threshold = 0.5 * contrast / s as f32;
        for l in 1..=s {
            for y in 5..bh - 5 {
                for x in 5..bw - 5 {
                    let value = dogs[l][y * bw + x];
                    if value.abs() <= threshold || !is_extremum(&dogs, l, y, x, bw) {
                        continue;
                    }
                    // A finite, bounded 3-D Taylor offset keeps the native point
                    // stable without making a singular Hessian fatal.
                    let dx = (dogs[l][y * bw + x + 1] - dogs[l][y * bw + x - 1]) * 0.5;
                    let dy = (dogs[l][(y + 1) * bw + x] - dogs[l][(y - 1) * bw + x]) * 0.5;
                    let ds = (dogs[l + 1][y * bw + x] - dogs[l - 1][y * bw + x]) * 0.5;
                    let dxx = dogs[l][y * bw + x + 1] + dogs[l][y * bw + x - 1] - 2.0 * value;
                    let dyy = dogs[l][(y + 1) * bw + x] + dogs[l][(y - 1) * bw + x] - 2.0 * value;
                    let dxy = (dogs[l][(y + 1) * bw + x + 1]
                        - dogs[l][(y + 1) * bw + x - 1]
                        - dogs[l][(y - 1) * bw + x + 1]
                        + dogs[l][(y - 1) * bw + x - 1])
                        * 0.25;
                    let det = dxx * dyy - dxy * dxy;
                    let trace = dxx + dyy;
                    if det <= 0.0 || trace * trace * edge >= (edge + 1.0).powi(2) * det {
                        continue;
                    }
                    let ox = if dxx.abs() > 1e-7 {
                        (-dx / dxx).clamp(-0.5, 0.5)
                    } else {
                        0.0
                    };
                    let oy = if dyy.abs() > 1e-7 {
                        (-dy / dyy).clamp(-0.5, 0.5)
                    } else {
                        0.0
                    };
                    let os = if value.abs() > 1e-7 {
                        (-ds / value).clamp(-0.5, 0.5)
                    } else {
                        0.0
                    };
                    let response = (value + 0.5 * (dx * ox + dy * oy + ds * os)).abs();
                    if response * (s as f32) < contrast {
                        continue;
                    }
                    let sig = sigma0 * k.powf(l as f32);
                    let yi = (y as f32 + oy).round() as usize;
                    let xi = (x as f32 + ox).round() as usize;
                    let Some(ang) = orientation(&gs[l], bh, bw, yi, xi, sig) else {
                        continue;
                    };
                    let Some(desc) = sift_descriptor(&gs[l], bh, bw, yi, xi, ang, sig) else {
                        continue;
                    };
                    let factor = 2.0f64.powi(o as i32) / up;
                    candidates.push((
                        response,
                        (x as f64 + ox as f64) * factor,
                        (y as f64 + oy as f64) * factor,
                        sig as f64 * factor,
                        ang as f64 * 180.0 / std::f64::consts::PI,
                        o as i64,
                        desc.to_vec(),
                    ));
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
        out.response.push(score as f64);
        out.octave.push(octave);
        out.descriptors.extend(descriptor);
    }
    out
}

fn lcg(seed: &mut u32) -> f32 {
    *seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
    (*seed as f32 / u32::MAX as f32) * 2.0 - 1.0
}

fn orb_pairs() -> [[i16; 4]; 256] {
    let mut seed = 20_111_106u32;
    let mut out = [[0i16; 4]; 256];
    for pair in &mut out {
        loop {
            let a = [
                lcg(&mut seed) * 6.2,
                lcg(&mut seed) * 6.2,
                lcg(&mut seed) * 6.2,
                lcg(&mut seed) * 6.2,
            ];
            if a[0].hypot(a[1]) <= 13.0 && a[2].hypot(a[3]) <= 13.0 {
                *pair = [
                    a[0].round() as i16,
                    a[1].round() as i16,
                    a[2].round() as i16,
                    a[3].round() as i16,
                ];
                break;
            }
        }
    }
    out
}

fn fast_points(a: &[f32], h: usize, w: usize, threshold: f32) -> Vec<(usize, usize)> {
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
    let mut out = Vec::new();
    for y in 4..h.saturating_sub(4) {
        for x in 4..w.saturating_sub(4) {
            let p = a[y * w + x];
            let mut bright = [false; 32];
            let mut dark = [false; 32];
            for i in 0..32 {
                let (dx, dy) = CIRCLE[i % 16];
                let v = a[(y as isize + dy) as usize * w + (x as isize + dx) as usize];
                bright[i] = v > p + threshold;
                dark[i] = v < p - threshold;
            }
            let ok = (0..16).any(|start| (0..9).all(|j| bright[start + j]))
                || (0..16).any(|start| (0..9).all(|j| dark[start + j]));
            if ok {
                out.push((y, x));
            }
        }
    }
    out
}

/// ORB core: FAST-9, Harris ranking, centroid orientation, and steered BRIEF.
pub(crate) fn orb(
    input: &[f32],
    h: usize,
    w: usize,
    n_features: usize,
    n_levels: usize,
    scale_factor: f32,
    threshold: f32,
    harris_k: f32,
) -> OrbResult {
    let pairs = orb_pairs();
    let weights: Vec<f32> = (0..n_levels)
        .map(|l| scale_factor.powi(-2 * l as i32))
        .collect();
    let sum: f32 = weights.iter().sum();
    let alloc: Vec<usize> = weights
        .iter()
        .map(|v| (n_features as f32 * v / sum).round().max(0.0) as usize)
        .collect();
    let mut rows: Vec<(f32, f64, f64, f64, f64, i64, Vec<u8>)> = Vec::new();
    for lev in 0..n_levels {
        let scale = scale_factor.powi(lev as i32);
        let (mut level, lh, lw) = if lev == 0 {
            (input.to_vec(), h, w)
        } else {
            let sm = gaussian_f32(input, h, w, 0.5 * (scale * scale - 1.0).sqrt());
            let hh = ((h as f32 / scale).round() as usize).max(1);
            let ww = ((w as f32 / scale).round() as usize).max(1);
            let mut v = vec![0.0; hh * ww];
            for y in 0..hh {
                for x in 0..ww {
                    v[y * ww + x] = bilinear(&sm, h, w, y as f32 * scale, x as f32 * scale);
                }
            }
            (v, hh, ww)
        };
        if lh < 35 || lw < 35 || alloc[lev] == 0 {
            continue;
        }
        let points = fast_points(&level, lh, lw, threshold)
            .into_iter()
            .filter(|(y, x)| *y >= 15 && *x >= 15 && *y + 15 < lh && *x + 15 < lw)
            .collect::<Vec<_>>();
        let mut scored = Vec::new();
        for (y, x) in points {
            let gx = (level[y * lw + x + 1] - level[y * lw + x - 1]) * 0.5;
            let gy = (level[(y + 1) * lw + x] - level[(y - 1) * lw + x]) * 0.5;
            let a = gx * gx;
            let b = gy * gy;
            let c = gx * gy;
            let score = a * b - c * c - harris_k * (a + b) * (a + b);
            scored.push((score, y, x));
        }
        scored.sort_by(|a, b| b.0.total_cmp(&a.0));
        let smooth = gaussian_f32(&level, lh, lw, 2.0);
        for (score, y, x) in scored.into_iter().take(alloc[lev]) {
            let mut m01 = 0.0;
            let mut m10 = 0.0;
            for dy in -15..=15 {
                for dx in -15..=15 {
                    if dx * dx + dy * dy <= 225 {
                        let value =
                            level[(y as isize + dy) as usize * lw + (x as isize + dx) as usize];
                        m01 += value * dy as f32;
                        m10 += value * dx as f32;
                    }
                }
            }
            let angle = m01.atan2(m10);
            let c = angle.cos();
            let s = angle.sin();
            let mut desc = vec![0u8; 32];
            for (bit, p) in pairs.iter().enumerate() {
                let ax = (c * p[0] as f32 - s * p[1] as f32).round() as isize;
                let ay = (s * p[0] as f32 + c * p[1] as f32).round() as isize;
                let bx = (c * p[2] as f32 - s * p[3] as f32).round() as isize;
                let by = (s * p[2] as f32 + c * p[3] as f32).round() as isize;
                if smooth[(y as isize + ay) as usize * lw + (x as isize + ax) as usize]
                    < smooth[(y as isize + by) as usize * lw + (x as isize + bx) as usize]
                {
                    desc[bit / 8] |= 1 << (7 - bit % 8);
                }
            }
            let scale64 = scale as f64;
            rows.push((
                score,
                x as f64 * scale64,
                y as f64 * scale64,
                31.0 * scale64,
                angle as f64 * 180.0 / std::f64::consts::PI,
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
        out.response.push(score as f64);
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
    let mut d = vec![0.0f64; na * nb];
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
    let mut d = vec![0.0f64; na * nb];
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
