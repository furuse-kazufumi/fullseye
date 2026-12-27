//! `backends_measure1d._profile_edges`.

use crate::pictures::ndimage::{gaussian_filter, Edge};

/// Two peaks closer than this belong to the same edge.
const MERGE_SEP: f64 = 1.5;
/// Smoothing of the profile before the gradient.
const SMOOTH_SIGMA: f64 = 1.0;

/// Slopes closer than this part of the strongest are equal: only rounding tells them apart.
const EQUAL: f64 = 2.3e-10;

/// False when rounding decides which edges there are.
pub(super) fn kernel(prof: &[f64], out: &mut [f64]) -> bool {
    let n = prof.len();
    // p = ndimage.gaussian_filter1d(prof, sigma, mode="nearest"), only for size >= 3.
    let p = if n >= 3 {
        gaussian_filter(prof, 1, n, SMOOTH_SIGMA, Edge::Nearest)
    } else {
        prof.to_vec()
    };
    let m = p.len();
    // g = np.gradient(p): central differences inside, one sided differences at both ends.
    let mut g = vec![0.0; m];
    if m >= 2 {
        g[0] = p[1] - p[0];
        g[m - 1] = p[m - 1] - p[m - 2];
        for i in 1..m - 1 {
            g[i] = 0.5 * (p[i + 1] - p[i - 1]);
        }
    }
    // ag = np.abs(g)
    let ag: Vec<f64> = g.iter().map(|x| x.abs()).collect();
    let top = ag.iter().fold(1e-9, |m: f64, &x| m.max(x));
    let near = |a: f64, b: f64| (a - b).abs() <= EQUAL * top;
    // Local maxima of ag above 1e-9, with the sub pixel correction.
    let mut edges: Vec<(f64, f64, f64)> = Vec::new();
    for i in 1..m.saturating_sub(1) {
        let (left, here, right) = (ag[i - 1], ag[i], ag[i + 1]);
        if here > 0.5e-9 && (near(here, left) || near(here, right) || near(here, 1e-9)) {
            return false;
        }
        if here >= left && here >= right && here > 1e-9 {
            let den = left - 2.0 * here + right;
            let mut delta = if den.abs() > 1e-12 {
                0.5 * (left - right) / den
            } else {
                0.0
            };
            delta = delta.clamp(-1.0, 1.0);
            let sign = if g[i] >= 0.0 { 1.0 } else { -1.0 };
            edges.push((i as f64 + delta, here, sign));
        }
    }
    // Stable sort by position (equal positions keep their order), then merge.
    edges.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap_or(std::cmp::Ordering::Equal));
    let mut merged: Vec<(f64, f64, f64)> = Vec::with_capacity(edges.len());
    for &(pos, amp, sign) in &edges {
        let last = merged.len();
        if last > 0 {
            let gap = pos - merged[last - 1].0;
            if (gap - MERGE_SEP).abs() < 1e-9 || (gap < MERGE_SEP && near(amp, merged[last - 1].1))
            {
                return false;
            }
        }
        if last > 0 && pos - merged[last - 1].0 < MERGE_SEP {
            if amp > merged[last - 1].1 {
                merged[last - 1] = (pos, amp, sign);
            }
        } else {
            merged.push((pos, amp, sign));
        }
    }
    // out = [count, pos, amp, sign, ..., -9.0, ...]
    out[0] = merged.len() as f64;
    for (k, &(pos, amp, sign)) in merged.iter().enumerate() {
        out[1 + 3 * k] = pos;
        out[2 + 3 * k] = amp;
        out[3 + 3 * k] = sign;
    }
    for o in &mut out[1 + 3 * merged.len()..] {
        *o = -9.0;
    }
    true
}
