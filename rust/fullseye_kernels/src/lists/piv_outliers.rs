//! `pivops.piv_outlier_mask`.

/// PIV outlier mask for a 2-D scene flow.
///
/// `flow` holds the two components (dy, dx) as two planes of `height * width`
/// values, component 0 first, row by row.  Every pixel is compared with the
/// median of its eight neighbours, the picture being padded with replicated
/// edges; a pixel is an outlier when one component leaves that median by more
/// than `threshold * (median absolute deviation + epsilon)`, or when the flow
/// value itself is not finite.  `out` gets 1.0 for an outlier, 0.0 otherwise.
pub(super) fn kernel(
    flow: &[f64],
    height: usize,
    width: usize,
    threshold: f64,
    epsilon: f64,
    out: &mut [f64],
) {
    let n = height * width;
    let mut vals = [0.0f64; 8];
    let mut dev = [0.0f64; 8];
    let mut med = [0.0f64; 2];
    let mut res = [0.0f64; 2];
    for r in 0..height {
        // The three row offsets of the 3x3 tap, clamped to the picture (edge pad).
        let row_up = if r == 0 { 0 } else { (r - 1) * width };
        let row = r * width;
        let row_dn = if r + 1 == height {
            row
        } else {
            (r + 1) * width
        };
        let rows = [row_up, row, row_dn];
        for c in 0..width {
            let col_l = if c == 0 { 0 } else { c - 1 };
            let col_r = if c + 1 == width { c } else { c + 1 };
            let cols = [col_l, c, col_r];
            for comp in 0..2 {
                let base = comp * n;
                // Gather the eight neighbours, dropping the NaN ones.
                let mut k = 0;
                for i in 0..3 {
                    for j in 0..3 {
                        if i == 1 && j == 1 {
                            continue;
                        }
                        let v = flow[base + rows[i] + cols[j]];
                        if v == v {
                            vals[k] = v;
                            k += 1;
                        }
                    }
                }
                med[comp] = median_of(&mut vals[..k]);
                // The same taps again, now as distances to that median.
                let m = med[comp];
                let mut d = 0;
                for t in 0..k {
                    let a = (vals[t] - m).abs();
                    if a == a {
                        dev[d] = a;
                        d += 1;
                    }
                }
                res[comp] = median_of(&mut dev[..d]);
            }
            let f0 = flow[row + c];
            let f1 = flow[n + row + c];
            let n0 = (f0 - med[0]).abs() / (res[0] + epsilon);
            let n1 = (f1 - med[1]).abs() / (res[1] + epsilon);
            let bad = (n0 > threshold) || (n1 > threshold) || !f0.is_finite() || !f1.is_finite();
            out[row + c] = if bad { 1.0 } else { 0.0 };
        }
    }
}

/// Median of the values in `v` (none of them NaN): the middle one, or the mean
/// of the two middle ones when there is an even count.
fn median_of(v: &mut [f64]) -> f64 {
    let k = v.len();
    if k == 0 {
        return f64::NAN;
    }
    for i in 1..k {
        let x = v[i];
        let mut j = i;
        while j > 0 && v[j - 1] > x {
            v[j] = v[j - 1];
            j -= 1;
        }
        v[j] = x;
    }
    if k.is_multiple_of(2) {
        (v[k / 2 - 1] + v[k / 2]) / 2.0
    } else {
        v[k / 2]
    }
}
