//! `backends_segment2.sg_kmeans_intensity`.

use crate::regions::pairwise_sum;

/// Python's `round`: a half goes to the even neighbour.
fn round_half(x: f64) -> f64 {
    let floor = x.floor();
    let frac = x - floor;
    if frac < 0.5 {
        floor
    } else if frac > 0.5 {
        floor + 1.0
    } else if (floor as i64) % 2 == 0 {
        floor
    } else {
        floor + 1.0
    }
}

/// `np.percentile` (linear method) on ascending values: p = q/100*(n-1), then lerp.
fn percentile(sorted: &[f64], q: f64) -> f64 {
    let n = sorted.len();
    let p = q / 100.0 * (n as f64 - 1.0);
    let i = p.floor() as usize;
    if i + 1 >= n {
        return sorted[n - 1];
    }
    let t = p - i as f64;
    let (lo, hi) = (sorted[i], sorted[i + 1]);
    if t < 0.5 {
        lo + (hi - lo) * t
    } else {
        hi - (hi - lo) * (1.0 - t)
    }
}

pub(super) fn kernel(im: &[f64], height: usize, width: usize, a: f64, b: f64, out: &mut [f64]) {
    let _ = b;
    let n = height * width;
    let knob = if a.is_finite() {
        a.clamp(0.0, 1.0)
    } else {
        0.5
    };
    let k = 2 + round_half(knob * 4.0) as usize;
    let x: Vec<f64> = im.iter().map(|&v| v.max(0.0).min(1.0)).collect();
    if n < k {
        out.iter_mut().for_each(|o| *o = 0.0);
        return;
    }
    let mut sorted = x.clone();
    sorted.sort_by(|p, q| p.total_cmp(q));
    if sorted[n - 1] - sorted[0] < 1e-6 {
        out.iter_mut().for_each(|o| *o = 0.0);
        return;
    }
    // np.linspace(5.0, 95.0, k): step = 90/(k-1), the last value is exactly 95.
    let step = 90.0 / (k - 1) as f64;
    let mut cents = vec![0.0; k];
    for j in 0..k {
        let q = if j + 1 == k {
            95.0
        } else {
            j as f64 * step + 5.0
        };
        cents[j] = percentile(&sorted, q);
    }
    let mut labels = vec![0usize; n];
    let mut counts = vec![0usize; k];
    let mut buckets: Vec<Vec<f64>> = (0..k).map(|_| Vec::new()).collect();
    let mut new = vec![0.0; k];
    for _ in 0..100 {
        counts.iter_mut().for_each(|c| *c = 0);
        for i in 0..n {
            let v = x[i];
            let mut best = 0usize;
            let mut bestd = (v - cents[0]).abs();
            for j in 1..k {
                let d = (v - cents[j]).abs();
                if d < bestd {
                    bestd = d;
                    best = j;
                }
            }
            labels[i] = best;
            counts[best] += 1;
        }
        for bucket in buckets.iter_mut() {
            bucket.clear();
        }
        for i in 0..n {
            buckets[labels[i]].push(x[i]);
        }
        for j in 0..k {
            new[j] = if counts[j] == 0 {
                cents[j]
            } else {
                pairwise_sum(&buckets[j]) / counts[j] as f64
            };
        }
        let mut close = true;
        for j in 0..k {
            if (new[j] - cents[j]).abs() > 1e-9 + 1e-5 * cents[j].abs() {
                close = false;
                break;
            }
        }
        std::mem::swap(&mut cents, &mut new);
        if close {
            break;
        }
    }
    let mut bright = 0usize;
    for j in 1..k {
        if cents[j] > cents[bright] {
            bright = j;
        }
    }
    for (o, &l) in out.iter_mut().zip(&labels) {
        *o = if l == bright { 1.0 } else { 0.0 };
    }
}
