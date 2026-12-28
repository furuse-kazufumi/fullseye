//! `pointcloud._spfh`.

/// `np.linspace(p, q, n)`: n equally spaced values, the last one exactly `q`.
fn linspace(p: f64, q: f64, n: usize) -> Vec<f64> {
    let mut v = vec![0.0; n];
    if n == 0 {
        return v;
    }
    v[0] = p;
    if n > 1 {
        let step = (q - p) / (n - 1) as f64;
        for i in 1..n {
            v[i] = p + i as f64 * step;
        }
        v[n - 1] = q;
    }
    v
}

/// `np.searchsorted(edges, x, side="right") - 1`; a value equal to the last edge
/// lands in the last bin, values outside the edges are dropped.
fn column(edges: &[f64], x: f64, bins: usize) -> Option<usize> {
    // 丸め幅内のゼロは右側のビンへ。 / Put roundoff-sized zeros in the upper bin.
    if bins % 2 == 0 && x.abs() <= 64.0 * f64::EPSILON {
        return Some(bins / 2);
    }
    let mut lo = 0usize;
    let mut hi = edges.len();
    while lo < hi {
        let mid = (lo + hi) / 2;
        if edges[mid] <= x {
            lo = mid + 1;
        } else {
            hi = mid;
        }
    }
    let mut col = lo as isize - 1;
    if x == edges[bins] {
        col = (bins - 1) as isize;
    }
    if col >= 0 && (col as usize) < bins {
        Some(col as usize)
    } else {
        None
    }
}

/// Spherical phase histogram: every neighbour direction is expressed in the frame
/// of the point's own normal and binned into the 3 * bins histogram of the point.
pub(super) fn kernel(
    p: &[f64],
    nrm: &[f64],
    idx: &[i64],
    k: usize,
    bins: usize,
    out: &mut [f64],
) -> bool {
    let m = p.len() / 3;
    if bins == 0 || m == 0 {
        return true;
    }
    // The two edge tables are the same for every point.
    let ea = linspace(-1.0, 1.0, bins + 1);
    let et = linspace(-std::f64::consts::PI, std::f64::consts::PI, bins + 1);
    let floor = 64.0 * f64::EPSILON;
    let mut counts = vec![0.0f64; m * 3 * bins];
    let nk = k.saturating_sub(1); // idx[:, 1:] is empty when k < 2
    for i in 0..m {
        let u0 = nrm[3 * i];
        let u1 = nrm[3 * i + 1];
        let u2 = nrm[3 * i + 2];
        let x0 = p[3 * i];
        let x1 = p[3 * i + 1];
        let x2 = p[3 * i + 2];
        let base = i * 3 * bins;
        for j in 0..nk {
            let raw = idx[i * k + j + 1];
            let n = if raw < 0 {
                (raw + m as i64) as usize
            } else {
                raw as usize
            };
            let d0 = p[3 * n] - x0;
            let d1 = p[3 * n + 1] - x1;
            let d2 = p[3 * n + 2] - x2;
            let dist = (d0 * d0 + d1 * d1 + d2 * d2).sqrt();
            if dist.is_nan() || dist <= 0.0 {
                continue; // valid = dist > 0.0
            }
            let e0 = d0 / dist;
            let e1 = d1 / dist;
            let e2 = d2 / dist;
            let v0 = e1 * u2 - e2 * u1;
            let v1 = e2 * u0 - e0 * u2;
            let v2 = e0 * u1 - e1 * u0;
            let vn = (v0 * v0 + v1 * v1 + v2 * v2).sqrt();
            if vn.is_nan() || vn <= floor {
                continue; // valid &= vn > directional_floor
            }
            let n0 = nrm[3 * n];
            let n1 = nrm[3 * n + 1];
            let n2 = nrm[3 * n + 2];
            let v0 = v0 / vn;
            let v1 = v1 / vn;
            let v2 = v2 / vn;
            let w0 = u1 * v2 - u2 * v1;
            let w1 = u2 * v0 - u0 * v2;
            let w2 = u0 * v1 - u1 * v0;
            let f0 = v0 * n0 + v1 * n1 + v2 * n2;
            let f1 = e0 * u0 + e1 * u1 + e2 * u2;
            let pi = std::f64::consts::PI;
            let mut f2 = (w0 * n0 + w1 * n1 + w2 * n2).atan2(u0 * n0 + u1 * n1 + u2 * n2);
            // ±π は同じ角度。 / Both representations of π belong in the last bin.
            if f2 <= -pi + 8.0 * f64::EPSILON {
                f2 = pi;
            }
            let rounded_zero = bins % 2 == 0 && f2.abs() <= floor;
            if !rounded_zero && et.iter().any(|e| f2 != *e && (f2 - e).abs() < 1e-12) {
                // the last digit of the angle decides the column
                return false;
            }
            if let Some(c) = column(&ea, f0, bins) {
                counts[base + c] += 1.0;
            }
            if let Some(c) = column(&ea, f1, bins) {
                counts[base + bins + c] += 1.0;
            }
            if let Some(c) = column(&et, f2, bins) {
                counts[base + 2 * bins + c] += 1.0;
            }
        }
    }
    for i in 0..m {
        for s in 0..3 {
            let base = (i * 3 + s) * bins;
            let mut total = 0.0;
            for b in 0..bins {
                total += counts[base + b];
            }
            for b in 0..bins {
                out[base + b] = if total > 0.0 {
                    counts[base + b] * 100.0 / total
                } else {
                    0.0
                };
            }
        }
    }
    true
}

#[cfg(test)]
mod tests {
    use super::{column, linspace};

    #[test]
    fn rounded_zero_angles_use_the_upper_bin() {
        for (limit, bins) in [(1.0, 8), (std::f64::consts::PI, 14)] {
            let edges = linspace(-limit, limit, bins + 1);
            for angle in [-4.0 * f64::EPSILON, 0.0, 4.0 * f64::EPSILON] {
                assert_eq!(column(&edges, angle, bins), Some(bins / 2));
            }
            assert_eq!(column(&edges, -1e-9, bins), Some(bins / 2 - 1));
        }
    }
}
