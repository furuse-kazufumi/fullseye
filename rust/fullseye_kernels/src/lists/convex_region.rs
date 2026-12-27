//! `segcontour._cen_solve`.

/// Total-variation (ROF) image denoising solved with a Chambolle–Pock scheme.
///
/// The picture `r` holds `height * width` values in row-major order, `u0`,
/// `px0` and `py0` are the starting values of the primal image and of the two
/// dual (gradient) fields, `mu` weights the regulariser and `n_inner` is the
/// number of iterations.  `out` receives `u`, `px`, `py` (each `height * width`
/// values, row by row) and finally the value `primal - dual`.
pub(super) fn kernel(
    r: &[f64],
    mu: f64,
    u0: &[f64],
    px0: &[f64],
    py0: &[f64],
    height: usize,
    width: usize,
    n_inner: usize,
    out: &mut [f64],
) {
    let n = height * width;
    let mut u = u0.to_vec();
    let mut ub = u0.to_vec();
    let mut px = px0.to_vec();
    let mut py = py0.to_vec();
    let tau = 0.35;
    let sig = 0.35;
    let lo = -mu;
    let last = width.saturating_sub(1);

    for _ in 0..n_inner {
        for row in 0..height {
            let base = row * width;
            let below = base + width;
            let has_below = row + 1 < height;
            for col in 0..width {
                let cur = ub[base + col];
                // _fwd: the last column of dx and the last row of dy are zero.
                let dx = if col < last {
                    ub[base + col + 1] - cur
                } else {
                    0.0
                };
                let dy = if has_below {
                    ub[below + col] - cur
                } else {
                    0.0
                };
                let p = (px[base + col] + sig * dx).max(lo).min(mu);
                let q = (py[base + col] + sig * dy).max(lo).min(mu);
                px[base + col] = p;
                py[base + col] = q;
                // _fwd_adjoint: the last column of px and the last row of py are
                // replaced by zero before the divergence is formed.
                let wx = if col < last { p } else { 0.0 };
                let wy = if has_below { q } else { 0.0 };
                let left = if col > 0 { px[base + col - 1] } else { 0.0 };
                let up = if row > 0 { py[base - width + col] } else { 0.0 };
                let div = ((left - wx) + up) - wy;
                let un = (u[base + col] - tau * (div + r[base + col]))
                    .max(0.0)
                    .min(1.0);
                ub[base + col] = 2.0 * un - u[base + col];
                u[base + col] = un;
            }
        }
    }

    out[..n].copy_from_slice(&u);
    out[n..2 * n].copy_from_slice(&px);
    out[2 * n..3 * n].copy_from_slice(&py);
}
