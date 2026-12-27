//! `mathgeometry._bspline_basis_local`.

/// Local B-spline basis (Cox–de Boor) for every query value.
///
/// `out` receives first all column numbers (`p + 1` per `u` value, namely
/// `span - p + j`) and then all basis values in the same order.
pub(super) fn kernel(knots: &[f64], p: usize, n_ctrl: usize, u: &[f64], out: &mut [f64]) {
    let k = p + 1;
    let n = u.len();
    let off = n * k;
    let lo = p as isize;
    let hi = n_ctrl as isize - 1;
    let mut left = vec![0.0; k];
    let mut right = vec![0.0; k];
    for (row, &value) in u.iter().enumerate() {
        let base = row * k;
        let obase = off + base;
        // values[row, :] = np.ones(p + 1)
        for j in 0..k {
            out[obase + j] = 1.0;
        }
        // searchsorted(U, u, side="right") - 1, clipped to [p, n_ctrl - 1]
        let mut span = knots.partition_point(|&x| x <= value) as isize - 1;
        if span < lo {
            span = lo;
        }
        if span > hi {
            span = hi;
        }
        let span = span as usize;
        // column numbers: spans - p + arange(p + 1)
        let c0 = span as isize - p as isize;
        for j in 0..k {
            out[base + j] = (c0 + j as isize) as f64;
        }
        for j in 1..k {
            left[j] = value - knots[span + 1 - j];
            right[j] = knots[span + j] - value;
            let mut saved = 0.0;
            for r in 0..j {
                let den = right[r + 1] + left[j - r];
                let term = if den != 0.0 {
                    out[obase + r] / den
                } else {
                    0.0
                };
                out[obase + r] = saved + right[r + 1] * term;
                saved = left[j - r] * term;
            }
            out[obase + j] = saved;
        }
    }
}
